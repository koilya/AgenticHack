"""Offline guard: every test runs on the offline defaults, whatever the shell or .env says.

Without this, `uv run --env-file .env pytest` would run tests against the live setup:
STORE=mongo writes sample ledger entries into the real Atlas database, LLM_MODE=live and
LIVE_SEARCH=on call paid APIs, and tests that do not redirect the ledger write into out/.

Before each test this:
- sets the offline defaults (SPEC.md section 2) and a test-only GATE_SECRET;
- removes API keys, so nothing can reach a paid service even if a test flips a switch;
- points the JSON store's ledger, receipts, profiles and sign-ups at a temp folder;
- clears the in-process caches (Mongo connection, web search, cognee answers).

MONGODB_URI is kept: tests/test_store.py uses it, when set, for contract tests against a
real MongoDB, in its own `hang_test` database, which it drops afterwards.
Individual tests can still override any of this with their own monkeypatch.
"""

from __future__ import annotations

import pytest

from giving import graph_memory, ledger, pay, store, web_signals

OFFLINE = {
    "LLM_MODE": "mock",
    "LIVE_SEARCH": "off",
    "STORE": "json",
    "PROSPECT_ENGINE": "rules",
    "GATE_SECRET": "test-secret",
    "CACHING": "false",
}
SECRETS = ("ANTHROPIC_API_KEY", "LLM_API_KEY", "YDC_API_KEY")


@pytest.fixture(autouse=True)
def offline_defaults(tmp_path, monkeypatch):
    for name, value in OFFLINE.items():
        monkeypatch.setenv(name, value)
    for name in SECRETS:
        monkeypatch.delenv(name, raising=False)

    out = tmp_path / "out"
    monkeypatch.setattr(ledger, "LEDGER_PATH", out / "ledger.jsonl")
    monkeypatch.setattr(pay, "RECEIPTS_DIR", out / "receipts")

    monkeypatch.setattr(store, "_MONGO", {})
    for module, name in (
        (web_signals, "_CACHE"),
        (web_signals, "_FUNDER_CACHE"),
        (graph_memory, "_CACHE"),
    ):
        if hasattr(module, name):
            monkeypatch.setattr(module, name, {})
