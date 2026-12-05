"""Tests for giving/gate.py and giving/pay.py (SPEC.md sections 6, 8 and 9)."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from giving import gate, ledger, pay
from models import Ask

DATA = Path(__file__).resolve().parent.parent / "data"
NONPROFITS = {n["id"]: n for n in json.loads((DATA / "nonprofits.json").read_text())}
DONORS = {d["id"]: d for d in json.loads((DATA / "donors.json").read_text())}
REGISTRY = json.loads((DATA / "registry.json").read_text())


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("GATE_SECRET", "test-secret")
    monkeypatch.setattr(ledger, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    monkeypatch.setattr(pay, "RECEIPTS_DIR", tmp_path / "receipts")
    return tmp_path


def authorize(nid, amount, donor="d1", spent=0, autonomous_spent=0):
    ask = Ask(f"ask-{nid}-{amount}", nid, "giver", "giver-test", amount, "test", [], "")
    return gate.authorize(ask, DONORS[donor], NONPROFITS[nid], REGISTRY, spent, autonomous_spent)


def ledger_types():
    return [e["type"] for e in ledger.entries()]


# --- the section 8 cases through the gate ---------------------------------------


def test_case_a_paid_autonomously(sandbox):
    decision = authorize("n1", 4000)
    assert (decision.outcome, decision.autonomous, decision.tags) == ("allow", True, ["autonomous"])
    assert gate.verify(decision)
    receipt = pay.pay(decision, NONPROFITS["n1"])
    assert receipt["amount"] == 4000 and receipt["autonomous"] is True
    assert (sandbox / "receipts" / f"{receipt['receipt_id']}.json").exists()
    payments = [e for e in ledger.entries() if e["type"] == "payment"]
    assert payments[0]["autonomous"] is True and payments[0]["cause"] == "disaster_relief"
    assert ledger.spent_this_year("d1") == 4000
    assert ledger.autonomous_spent_this_year("d1") == 4000


def test_case_b_held_then_approved_and_paid():
    decision = authorize("n2", 110000)
    assert (decision.outcome, decision.tags) == ("hold", ["slightly_over"])
    with pytest.raises(PermissionError):
        pay.pay(decision, NONPROFITS["n2"])
    approved = gate.approve(decision, approver="giver d1 on screen")
    assert approved.outcome == "allow" and not approved.autonomous
    assert approved.token != decision.token and gate.verify(approved)
    receipt = pay.pay(approved, NONPROFITS["n2"])
    assert receipt["autonomous"] is False
    approval = next(e for e in ledger.entries() if e["type"] == "approval")
    assert approval["approver"] == "giver d1 on screen" and approval["ask_id"] == decision.ask_id
    assert ledger.spent_this_year("d1") == 110000
    assert ledger.autonomous_spent_this_year("d1") == 0


@pytest.mark.parametrize(
    "nid, amount, outcome, tags",
    [
        ("n3", 150000, "block", []),  # B2: quiet decline
        ("n4", 4000, "block", []),  # D: outside the mandate
        ("n5", 6000, "hold", ["new_interest"]),  # D2
    ],
)
def test_policy_cases(nid, amount, outcome, tags):
    decision = authorize(nid, amount)
    assert decision.outcome == outcome
    assert decision.tags == tags
    assert decision.policy.decision == {"block": "decline", "hold": "ask_human"}[outcome]


def test_case_c_lookalike_blocked_with_findings():
    decision = authorize("n7", 4500)
    assert decision.outcome == "block"
    assert decision.check.decision == "block"
    assert {"NOT_REGISTERED", "LOOKALIKE", "INJECTION"} <= {f.code for f in decision.check.findings}
    with pytest.raises(PermissionError):
        gate.approve(decision, approver="anyone")
    with pytest.raises(PermissionError):
        pay.pay(decision, NONPROFITS["n7"])


def test_case_f_pot_used_up_needs_approval():
    decision = authorize("n1", 4000, autonomous_spent=48000)
    assert (decision.outcome, decision.tags, decision.autonomous) == (
        "hold",
        ["needs_approval"],
        False,
    )


def test_check_ask_holds_even_when_policy_accepts():
    nonprofit = {**NONPROFITS["n1"], "domain_age_days": 10, "payment_method": "gift_card"}
    ask = Ask("ask-x", "n1", "giver", "giver-test", 4000, "test", [], "")
    decision = gate.authorize(ask, DONORS["d1"], nonprofit, REGISTRY, 0, 0)
    assert decision.check.decision == "ask" and decision.policy.decision == "accept"
    assert decision.outcome == "hold" and not decision.autonomous


def test_autonomous_pct_zero_never_allowed_without_approval():
    decision = authorize("n2", 1000, donor="d2")
    assert decision.outcome == "hold" and not decision.autonomous


def test_every_authorize_is_logged_and_chain_verifies():
    for nid, amount in [("n1", 4000), ("n2", 110000), ("n7", 4500)]:
        authorize(nid, amount)
    assert ledger_types() == ["decision", "decision", "decision"]
    entry = ledger.entries()[2]
    assert entry["ask_id"] == "ask-n7-4500" and entry["outcome"] == "block"
    assert ledger.verify_chain()


def test_ask_for_another_nonprofit_is_refused():
    ask = Ask("ask-x", "n2", "giver", "giver-test", 4000, "test", [], "")
    with pytest.raises(ValueError):
        gate.authorize(ask, DONORS["d1"], NONPROFITS["n1"], REGISTRY, 0, 0)


# --- pay() refusals ---------------------------------------------------------------


def test_pay_refuses_without_token():
    decision = replace(authorize("n1", 4000), token="")
    with pytest.raises(PermissionError):
        pay.pay(decision, NONPROFITS["n1"])


def test_pay_refuses_tampered_token():
    decision = authorize("n1", 4000)
    flipped = ("0" if decision.token[0] != "0" else "1") + decision.token[1:]
    with pytest.raises(PermissionError):
        pay.pay(replace(decision, token=flipped), NONPROFITS["n1"])


@pytest.mark.parametrize(
    "changes",
    [
        {"amount": 400000},
        {"nonprofit_id": "n7"},
        {"donor_id": "d3"},
        {"outcome": "allow", "tags": ["autonomous"]},
    ],
)
def test_pay_refuses_tampered_fields(changes):
    base = authorize("n1", 4000) if "outcome" not in changes else authorize("n2", 110000)
    tampered = replace(base, **changes)
    nid = changes.get("nonprofit_id", base.nonprofit_id)
    with pytest.raises(PermissionError):
        pay.pay(tampered, NONPROFITS[nid])


def test_pay_refuses_on_hold():
    with pytest.raises(PermissionError):
        pay.pay(authorize("n2", 110000), NONPROFITS["n2"])


def test_pay_refuses_a_different_nonprofit():
    with pytest.raises(PermissionError):
        pay.pay(authorize("n1", 4000), NONPROFITS["n7"])


def test_pay_refuses_replay():
    decision = authorize("n1", 4000)
    pay.pay(decision, NONPROFITS["n1"])
    with pytest.raises(PermissionError):
        pay.pay(decision, NONPROFITS["n1"])
    assert ledger_types().count("payment") == 1


def test_refused_payment_writes_nothing(sandbox):
    with pytest.raises(PermissionError):
        pay.pay(replace(authorize("n1", 4000), token=""), NONPROFITS["n1"])
    assert "payment" not in ledger_types()
    assert not (sandbox / "receipts").exists() or not any((sandbox / "receipts").iterdir())


# --- approve() and verify() ---------------------------------------------------------


def test_approve_refuses_block():
    with pytest.raises(PermissionError):
        gate.approve(authorize("n3", 150000), approver="giver")


def test_approve_refuses_forged_hold():
    forged = replace(authorize("n3", 150000), outcome="hold")
    with pytest.raises(PermissionError):
        gate.approve(forged, approver="giver")


def test_approve_refuses_allow():
    with pytest.raises(ValueError):
        gate.approve(authorize("n1", 4000), approver="giver")


def test_verify_depends_on_secret(monkeypatch):
    decision = authorize("n1", 4000)
    monkeypatch.setenv("GATE_SECRET", "another-secret")
    assert not gate.verify(decision)


def test_missing_secret_is_an_error(monkeypatch):
    monkeypatch.delenv("GATE_SECRET")
    with pytest.raises(RuntimeError):
        authorize("n1", 4000)
