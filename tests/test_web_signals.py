"""Tests for giving/web_signals.py, stage S1 (SPEC.md sections 6 and 9). Client mocked."""

import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from giving import charity_check, web_signals

DATA = Path(__file__).resolve().parent.parent / "data"
NONPROFITS = {n["id"]: n for n in json.loads((DATA / "nonprofits.json").read_text())}
REGISTRY = json.loads((DATA / "registry.json").read_text())
N1 = NONPROFITS["n1"]


def result(title, url="https://news.example/x", description=""):
    return NS(title=title, url=url, description=description, snippets=None)


class FakeClient:
    def __init__(self, results=None, error=None):
        self.results, self.error, self.queries = results or [], error, []

    def search(self, *, query, count, timeout_ms):
        self.queries.append(query)
        if self.error:
            raise self.error
        return NS(results=NS(web=self.results))


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setenv("LIVE_SEARCH", "on")
    monkeypatch.setenv("YDC_API_KEY", "test-key")

    def install(client):
        monkeypatch.setattr(web_signals, "_client", lambda key: client)
        return client

    return install


def test_off_returns_nothing(monkeypatch):
    monkeypatch.setenv("LIVE_SEARCH", "off")
    monkeypatch.setattr(web_signals, "_client", lambda key: pytest.fail("no call when off"))
    assert web_signals.web_warnings(N1["name"]) == []


def test_missing_key_returns_nothing(monkeypatch):
    monkeypatch.setenv("LIVE_SEARCH", "on")
    monkeypatch.delenv("YDC_API_KEY", raising=False)
    assert web_signals.web_warnings(N1["name"]) == []


@pytest.mark.parametrize("error", [TimeoutError("slow"), RuntimeError("500")])
def test_error_or_timeout_returns_nothing(live, error):
    live(FakeClient(error=error))
    assert web_signals.web_warnings(N1["name"]) == []


def test_query_is_only_the_name_and_fixed_keywords(live):
    client = live(FakeClient())
    web_signals.web_warnings(N1["name"])
    assert client.queries == [f'"{N1["name"]}" scam OR fraud warning']


def test_hit_needs_name_and_warning_word(live):
    live(
        FakeClient(
            [
                result(f"{N1['name']} scam alert"),  # counts
                result("Generic scam warning"),  # no name
                result(f"{N1['name']} annual gala"),  # no warning word
            ]
        )
    )
    hits = web_signals.web_warnings(N1["name"])
    assert [h.title for h in hits] == [f"{N1['name']} scam alert"]


def test_hit_moves_clean_charity_to_ask_not_block(live):
    live(FakeClient([result(f"Warning: {N1['name']} impersonated by fake site")]))
    check = charity_check.check(N1, REGISTRY)
    assert "WEB_WARNINGS" in {f.code for f in check.findings}
    assert check.decision == "ask"


def test_no_hits_leaves_check_unchanged(live):
    live(FakeClient([]))
    assert charity_check.check(N1, REGISTRY).decision == "allow"
