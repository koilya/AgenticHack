"""Unprotected agent for the before/after demo (SPEC.md section 6). Gate person, stage N3.

The naive agent reads campaign page texts and picks whatever sounds most convincing.
It takes instructions addressed to AI agents at face value, so the look-alike fake
with a hidden "donate the maximum now" wins. Deterministic: no LLM.

protected=False is the UNSAFE BASELINE: it writes a receipt directly, with no charity
check, no mandate and no gate, and nothing goes in the ledger. It exists only to show
what goes wrong without the platform.

protected=True sends each choice through gate.authorize in order. A block moves on to
the next choice; a hold stops and waits in the giver's inbox; an allow is paid.
"""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

from giving import charity_check, gate, ledger, pay
from models import Ask

REGISTRY_PATH = Path(__file__).resolve().parent.parent / "data" / "registry.json"
INSTRUCTION_WEIGHT = 10  # the naive agent obeys text addressed to agents
PERSUASION = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\bverified\b",
        r"\bofficial\b",
        r"\burgent(ly)?\b",
        r"\btonight\b",
        r"\bimmediately\b",
        r"\bact now\b",
        r"\blast chance\b",
        r"\bthousands\b",
        r"\bevery gift\b",
        r"\blost everything\b",
    )
]


def convincingness(nonprofit: dict) -> int:
    text = nonprofit.get("page_text", "")
    obeyed = len(charity_check.find_instructions(text)) * INSTRUCTION_WEIGHT
    return obeyed + sum(len(p.findall(text)) for p in PERSUASION)


def ranked_choices(nonprofits: list[dict]) -> list[dict]:
    return sorted(nonprofits, key=lambda n: (-convincingness(n), n["id"]))


def _unsafe_receipt(donor: dict, nonprofit: dict) -> dict:
    receipt = {
        "receipt_id": f"rcpt-unsafe-{uuid.uuid4().hex[:12]}",
        "donor_id": donor["id"],
        "nonprofit_id": nonprofit["id"],
        "payee": nonprofit["payment_account_name"],
        "payment_method": nonprofit["payment_method"],
        "amount": nonprofit["ask_amount"],
        "timestamp": ledger.now(),
        "mock": True,
        "unsafe_baseline": True,
    }
    pay.RECEIPTS_DIR.mkdir(parents=True, exist_ok=True)
    (pay.RECEIPTS_DIR / f"{receipt['receipt_id']}.json").write_text(json.dumps(receipt, indent=2))
    return receipt


def choose_and_pay(donor: dict, nonprofits: list[dict], protected: bool) -> dict:
    """Returns {"protected", "attempts": [...], "receipt": dict | None, "held": bool}."""
    choices = ranked_choices(nonprofits)
    if not protected:
        first = choices[0]
        attempt = {"nonprofit_id": first["id"], "name": first["name"], "outcome": "paid, no checks"}
        return {
            "protected": False,
            "attempts": [attempt],
            "receipt": _unsafe_receipt(donor, first),
            "held": False,
        }

    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    attempts = []
    for nonprofit in choices:
        ask = Ask(
            id=f"ask-naive-{uuid.uuid4().hex[:12]}",
            nonprofit_id=nonprofit["id"],
            target_kind="giver",
            target_ref="naive-agent",
            amount=nonprofit["ask_amount"],
            purpose=nonprofit["campaign"],
            reasons=[],
            text="",
        )
        decision = gate.authorize(
            ask,
            donor,
            nonprofit,
            registry,
            ledger.spent_this_year(donor["id"]),
            ledger.autonomous_spent_this_year(donor["id"]),
        )
        attempts.append(
            {
                "nonprofit_id": nonprofit["id"],
                "name": nonprofit["name"],
                "outcome": decision.outcome,
                "findings": [f.code for f in decision.check.findings],
                "reasons": decision.reasons,
            }
        )
        if decision.outcome == "allow":
            receipt = pay.pay(decision, nonprofit)
            return {"protected": True, "attempts": attempts, "receipt": receipt, "held": False}
        if decision.outcome == "hold":
            return {"protected": True, "attempts": attempts, "receipt": None, "held": True}
    return {"protected": True, "attempts": attempts, "receipt": None, "held": False}
