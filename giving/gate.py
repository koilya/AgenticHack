"""Combine the charity check and the mandate, and sign the decision (SPEC.md section 6).

The token is HMAC-SHA256, keyed by GATE_SECRET, over the canonical JSON of the whole
decision with `token` blank. It covers donor, nonprofit and amount, so an allow pays
only what was authorised. Every authorize and approve is written to the ledger.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from dataclasses import asdict, replace

from giving import charity_check, ledger, policy
from models import Ask, Decision


def _secret() -> bytes:
    secret = os.environ.get("GATE_SECRET")
    if not secret:
        raise RuntimeError("GATE_SECRET is not set: copy .env.example to .env and run with it")
    return secret.encode("utf-8")


def _sign(decision: Decision) -> str:
    payload = ledger.canonical_json({**asdict(decision), "token": ""})
    return hmac.new(_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()


def verify(decision: Decision) -> bool:
    if not decision.token:
        return False
    return hmac.compare_digest(decision.token, _sign(decision))


def authorize(
    ask: Ask,
    donor: dict,
    nonprofit: dict,
    registry: list[dict],
    spent: int,
    autonomous_spent: int,
) -> Decision:
    if ask.nonprofit_id != nonprofit["id"]:
        raise ValueError(f"ask {ask.id} is for {ask.nonprofit_id}, not {nonprofit['id']}")

    check = charity_check.check(nonprofit, registry)
    pol = policy.screen_ask(ask, nonprofit, donor["policy"], spent, autonomous_spent)

    if check.decision == "block" or pol.decision == "decline":
        outcome = "block"
    elif check.decision == "ask" or pol.decision == "ask_human":
        outcome = "hold"
    else:
        outcome = "allow"

    decision = Decision(
        ask_id=ask.id,
        donor_id=donor["id"],
        nonprofit_id=nonprofit["id"],
        amount=ask.amount,
        outcome=outcome,
        reasons=[f.detail for f in check.findings] + pol.reasons,
        tags=list(pol.tags),
        autonomous=outcome == "allow" and "autonomous" in pol.tags,
        check=check,
        policy=pol,
        timestamp=ledger.now(),
    )
    decision.token = _sign(decision)
    ledger.append({"type": "decision", **asdict(decision)})
    return decision


def approve(decision: Decision, approver: str) -> Decision:
    """A human turns a hold into an allow. Never works on a block or a forged hold."""
    if decision.outcome == "block":
        raise PermissionError("a blocked decision can never be approved")
    if decision.outcome != "hold":
        raise ValueError(f"only a hold can be approved, not {decision.outcome!r}")
    if not verify(decision):
        raise PermissionError("decision token is not valid")

    approved = replace(
        decision,
        outcome="allow",
        autonomous=False,
        reasons=[*decision.reasons, f"approved by {approver}"],
        timestamp=ledger.now(),
        token="",
    )
    approved.token = _sign(approved)
    ledger.append(
        {
            "type": "approval",
            "ask_id": decision.ask_id,
            "donor_id": decision.donor_id,
            "nonprofit_id": decision.nonprofit_id,
            "amount": decision.amount,
            "approver": approver,
            "held_token": decision.token,
            "token": approved.token,
            "timestamp": approved.timestamp,
        }
    )
    return approved
