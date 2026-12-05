"""Tests for giving/web_signals.py and the WEB_WARNINGS finding (SPEC.md sections 2, 6, 9; S1).

The You.com client is replaced by a fake `youdotcom` module: no network.
"""

import json
import sys
import types
from pathlib import Path
from typing import ClassVar

import pytest

from giving import charity_check, web_signals

DATA = Path(__file__).resolve().parent.parent / "data"
NONPROFITS = {n["id"]: n for n in json.loads((DATA / "nonprofits.json").read_text())}
DONORS = json.loads((DATA / "donors.json").read_text())
PROSPECTS = json.loads((DATA / "prospects.json").read_text())
REGISTRY = json.loads((DATA / "registry.json").read_text())
NAME = "Coastal Wildfire Relief Fund"


def result(title="", snippet=None, url="https://news.example/a", description=None):
    return types.SimpleNamespace(
        title=title, url=url, snippets=[snippet] if snippet else None, description=description
    )


class FakeYou:
    calls: ClassVar[list[dict]] = []
    clients: ClassVar[list[dict]] = []
    web: ClassVar[list] = []
    error: ClassVar[Exception | None] = None

    def __init__(self, **kwargs):
        FakeYou.clients.append(kwargs)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def search(self, **kwargs):
        FakeYou.calls.append(kwargs)
        if FakeYou.error:
            raise FakeYou.error
        return types.SimpleNamespace(results=types.SimpleNamespace(web=list(FakeYou.web)))


@pytest.fixture(autouse=True)
def fake_you(monkeypatch):
    FakeYou.calls, FakeYou.clients, FakeYou.web, FakeYou.error = [], [], [], None
    monkeypatch.setitem(sys.modules, "youdotcom", types.SimpleNamespace(You=FakeYou))
    monkeypatch.setattr(web_signals, "_CACHE", {})
    monkeypatch.setenv("LIVE_SEARCH", "on")
    monkeypatch.setenv("YDC_API_KEY", "test-key")
    return FakeYou


def test_off_returns_nothing_and_never_searches(monkeypatch):
    for value in ("off", "", "yes"):
        monkeypatch.setenv("LIVE_SEARCH", value)
        assert web_signals.web_warnings(NAME) == []
    monkeypatch.delenv("LIVE_SEARCH")
    assert web_signals.web_warnings(NAME) == []
    assert FakeYou.calls == []


@pytest.mark.parametrize(
    "error", [TimeoutError("timed out"), ConnectionError("down"), ValueError("bad")]
)
def test_errors_and_timeouts_return_nothing(error):
    FakeYou.error = error
    assert web_signals.web_warnings(NAME) == []


def test_missing_key_returns_nothing(monkeypatch):
    monkeypatch.delenv("YDC_API_KEY")
    assert web_signals.web_warnings(NAME) == []
    assert FakeYou.calls == []


def test_missing_sdk_returns_nothing(monkeypatch):
    monkeypatch.setitem(sys.modules, "youdotcom", None)  # import raises ImportError
    assert web_signals.web_warnings(NAME) == []


def test_query_is_only_the_name_and_fixed_keywords():
    web_signals.web_warnings(NAME)
    [call] = FakeYou.calls
    assert call["query"] == f"{NAME} scam OR fraud warning"
    assert call["count"] == 5 and call["timeout_ms"] == 5000
    assert call["knowledge"] is None and call["extraction"] is None
    assert FakeYou.clients[0]["timeout_ms"] == 5000


def test_no_person_or_giver_field_ever_reaches_a_query():
    for nonprofit in NONPROFITS.values():
        charity_check.check(nonprofit, REGISTRY)
    queries = " ".join(c["query"] for c in FakeYou.calls)
    assert len(FakeYou.calls) == len(NONPROFITS)
    for person in [*DONORS, *PROSPECTS]:
        assert person["name"] not in queries
    assert "CANARY" not in queries
    assert "Derek Halvorsen" not in queries  # the fake's payee, a personal name


def test_a_hit_needs_the_name_and_a_keyword():
    FakeYou.web = [
        result(f"{NAME} named in scam warning", url="https://news.example/1"),
        result("Unrelated charity fraud", snippet="another org", url="https://news.example/2"),
        result(f"{NAME} winter drive", snippet="families housed", url="https://news.example/3"),
        result("Regional news", snippet=f"Beware: {NAME.lower()} impersonators", url="https://x/4"),
        result("Alert", description=f"{NAME} fake site reported", url="https://x/5"),
    ]
    hits = web_signals.web_warnings(NAME)
    assert [h.url for h in hits] == ["https://news.example/1", "https://x/4", "https://x/5"]


def test_at_most_five_results_are_read():
    FakeYou.web = [result(f"{NAME} scam {i}", url=f"https://x/{i}") for i in range(8)]
    assert len(web_signals.web_warnings(NAME)) == 5


def test_results_are_cached_per_name():
    FakeYou.web = [result(f"{NAME} scam")]
    web_signals.web_warnings(NAME)
    web_signals.web_warnings(NAME)
    assert len(FakeYou.calls) == 1


def test_a_hit_adds_web_warnings_and_yields_ask_not_block():
    FakeYou.web = [result(f"{NAME} scam {i}", url=f"https://news.example/{i}") for i in range(5)]
    check = charity_check.check(NONPROFITS["n1"], REGISTRY)
    [finding] = [f for f in check.findings if f.code == "WEB_WARNINGS"]
    assert finding.penalty == 35
    assert finding.detail.count("https://") == 3  # up to 3 URLs
    assert (check.score, check.decision) == (65, "ask")


def test_web_warnings_never_turn_a_block_into_anything_else():
    FakeYou.web = [result("Coastal Wildfire Releif Fund scam", url="https://x/1")]
    assert charity_check.check(NONPROFITS["n7"], REGISTRY).decision == "block"


def test_off_means_no_web_warnings_finding(monkeypatch):
    monkeypatch.setenv("LIVE_SEARCH", "off")
    FakeYou.web = [result(f"{NAME} scam")]
    check = charity_check.check(NONPROFITS["n1"], REGISTRY)
    assert check.decision == "allow" and not check.findings
