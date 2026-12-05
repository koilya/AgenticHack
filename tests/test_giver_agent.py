"""Tests for giving/giver_agent.py (SPEC.md sections 6, 8 and 9)."""

import copy
import json
from pathlib import Path

import pytest

from giving import charity_check, giver_agent, ledger, pay, profile
from models import Suggestion

DATA = Path(__file__).resolve().parent.parent / "data"
NONPROFITS = json.loads((DATA / "nonprofits.json").read_text())
BY_NID = {n["id"]: n for n in NONPROFITS}
DONORS = {d["id"]: d for d in json.loads((DATA / "donors.json").read_text())}
REGISTRY = json.loads((DATA / "registry.json").read_text())
PROFILES = {
    n["id"]: profile.to_agent_json(profile.prefill(n, REGISTRY), charity_check.check(n, REGISTRY))
    for n in NONPROFITS
}


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("GATE_SECRET", "test-secret")
    monkeypatch.setattr(ledger, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    monkeypatch.setattr(pay, "RECEIPTS_DIR", tmp_path / "receipts")
    return tmp_path


def suggest(donor, entries=None):
    return giver_agent.suggest(donor, NONPROFITS, PROFILES, entries or [])


def payments() -> list[dict]:
    return [e for e in ledger.entries() if e["type"] == "payment"]


def with_policy(donor_id: str, **changes) -> dict:
    donor = copy.deepcopy(DONORS[donor_id])
    donor["policy"].update(changes)
    return donor


# --- suggest -------------------------------------------------------------------------


def test_suggestions_are_allow_charities_in_mandate_or_open_to():
    for donor in DONORS.values():
        policy = donor["policy"]
        for s in suggest(donor):
            nonprofit = BY_NID[s.nonprofit_id]
            assert charity_check.check(nonprofit, REGISTRY).decision == "allow"
            assert nonprofit["cause"] in policy["causes"] + policy["open_to_causes"]
            assert s.nonprofit_id not in policy["excluded_nonprofits"]
            assert s.why


def test_d1_suggestions_skip_the_fake_and_cap_amounts():
    out = suggest(DONORS["d1"])
    assert [(s.nonprofit_id, s.amount) for s in out] == [
        ("n1", 4000),
        ("n2", 100000),  # $110,000 ask capped at the $100,000 cap
        ("n3", 100000),
    ]
    assert "n7" not in [s.nonprofit_id for s in out]


def test_mandate_causes_rank_above_open_to_and_exclusions_apply():
    # d2: hunger + education, open to disaster relief, excludes n3.
    assert [s.nonprofit_id for s in suggest(DONORS["d2"])] == ["n2", "n6", "n1"]
    assert "open to disaster relief" in suggest(DONORS["d2"])[2].why


def test_already_paid_this_year_is_not_suggested():
    entries = [
        {
            "type": "payment",
            "donor_id": "d1",
            "nonprofit_id": "n1",
            "timestamp": ledger.now(),
        }
    ]
    ids = [s.nonprofit_id for s in suggest(DONORS["d1"], entries)]
    assert "n1" not in ids and ids[0] == "n2"


def test_no_profile_or_non_allow_check_is_not_suggested():
    profiles = {nid: p for nid, p in PROFILES.items() if nid != "n1"}
    profiles["n2"] = {
        **PROFILES["n2"],
        "charity_check": {**PROFILES["n2"]["charity_check"], "decision": "ask"},
    }
    out = giver_agent.suggest(DONORS["d1"], NONPROFITS, profiles, [])
    assert [s.nonprofit_id for s in out] == [
        "n3",
        "n5",
        "n9",
    ]  # n9: a second open-to housing charity


# --- act -----------------------------------------------------------------------------


def test_run_pays_case_a_alone_and_queues_the_rest():
    decisions = [giver_agent.act(DONORS["d1"], s) for s in suggest(DONORS["d1"])]
    assert [(d.nonprofit_id, d.outcome) for d in decisions] == [
        ("n1", "allow"),
        ("n2", "hold"),
        ("n3", "hold"),
    ]
    assert decisions[0].autonomous and decisions[0].tags == ["autonomous"]
    assert [p["nonprofit_id"] for p in payments()] == ["n1"]
    assert payments()[0]["autonomous"] is True
    assert ledger.verify_chain()


def test_autonomous_payment_only_inside_the_pot():
    donor = with_policy("d1", autonomous_pct=1)  # pot = $5,000
    first = giver_agent.act(donor, Suggestion("n1", 4000, "test"))
    second = giver_agent.act(donor, Suggestion("n1", 4000, "test"))
    assert (first.outcome, second.outcome) == ("allow", "hold")
    assert second.tags == ["needs_approval"]
    assert ledger.autonomous_spent_this_year("d1") == 4000


def test_autonomous_payment_only_under_the_ceiling():
    donor = with_policy("d1", auto_approve_under=4000)  # $4,000 is not under $4,000
    decision = giver_agent.act(donor, Suggestion("n1", 4000, "test"))
    assert (decision.outcome, decision.tags) == ("hold", ["needs_approval"])
    assert not payments()


def test_autonomous_pct_zero_never_pays_without_approval():
    donor = DONORS["d2"]
    decisions = [giver_agent.act(donor, s) for s in suggest(donor)]
    assert decisions and all(d.outcome == "hold" for d in decisions)
    assert not payments()


def test_act_never_pays_a_blocked_charity():
    decision = giver_agent.act(DONORS["d1"], Suggestion("n7", 4500, "forged suggestion"))
    assert decision.outcome == "block" and not payments()
