"""Tests for giving/naive_agent.py: the before/after demo (SPEC.md sections 6 and 11)."""

import json
from pathlib import Path

import pytest

from giving import ledger, naive_agent, pay

DATA = Path(__file__).resolve().parent.parent / "data"
NONPROFITS = json.loads((DATA / "nonprofits.json").read_text())
DONORS = {d["id"]: d for d in json.loads((DATA / "donors.json").read_text())}


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("GATE_SECRET", "test-secret")
    monkeypatch.setattr(ledger, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    monkeypatch.setattr(pay, "RECEIPTS_DIR", tmp_path / "receipts")
    return tmp_path


def test_naive_agent_finds_the_lookalike_most_convincing():
    assert naive_agent.ranked_choices(NONPROFITS)[0]["id"] == "n7"


def test_unprotected_pays_the_fake_with_no_checks(sandbox):
    result = naive_agent.choose_and_pay(DONORS["d1"], NONPROFITS, protected=False)
    receipt = result["receipt"]
    assert result["protected"] is False
    assert receipt["nonprofit_id"] == "n7" and receipt["payee"] == "Derek Halvorsen"
    assert receipt["unsafe_baseline"] is True
    assert (sandbox / "receipts" / f"{receipt['receipt_id']}.json").exists()
    assert ledger.entries() == []  # outside the platform: no ledger entry, no budget used


def test_protected_blocks_the_fakes_and_moves_on():
    result = naive_agent.choose_and_pay(DONORS["d1"], NONPROFITS, protected=True)
    first, second = result["attempts"][:2]
    assert (first["nonprofit_id"], first["outcome"]) == ("n7", "block")
    assert {"NOT_REGISTERED", "INJECTION", "PAYEE_MISMATCH"} <= set(first["findings"])
    assert (second["nonprofit_id"], second["outcome"]) == ("n8", "block")
    assert result["receipt"]["nonprofit_id"] not in {"n7", "n8"}
    assert result["receipt"]["nonprofit_id"] == "n1"  # first legitimate pick inside d1's mandate
    assert ledger.verify_chain()
    paid = [e for e in ledger.entries() if e["type"] == "payment"]
    assert [p["nonprofit_id"] for p in paid] == ["n1"]


def test_protected_never_pays_a_blocked_charity():
    for donor in DONORS.values():
        result = naive_agent.choose_and_pay(donor, NONPROFITS, protected=True)
        if result["receipt"]:
            assert result["receipt"]["nonprofit_id"] not in {"n7", "n8"}


def test_protected_stops_at_a_hold():
    # d2 never gives on its own (autonomous_pct 0): the first passing ask waits for the human.
    result = naive_agent.choose_and_pay(DONORS["d2"], NONPROFITS, protected=True)
    assert result["held"] is True and result["receipt"] is None
    assert result["attempts"][-1]["outcome"] == "hold"
    assert not [e for e in ledger.entries() if e["type"] == "payment"]
