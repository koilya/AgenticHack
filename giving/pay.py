"""Mock payment: no money moves (SPEC.md section 6).

Refuses anything but a validly signed allow for this nonprofit, and pays each
decision only once. Writes a receipt file and a `payment` ledger entry.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from giving import gate, ledger
from models import Decision

RECEIPTS_DIR = Path(__file__).resolve().parent.parent / "out" / "receipts"


def pay(decision: Decision, nonprofit: dict) -> dict:
    if decision.outcome != "allow":
        raise PermissionError(f"payment refused: decision is {decision.outcome!r}, not 'allow'")
    if not gate.verify(decision):
        raise PermissionError("payment refused: no valid gate token")
    if nonprofit["id"] != decision.nonprofit_id:
        raise PermissionError(
            f"payment refused: decision is for {decision.nonprofit_id}, not {nonprofit['id']}"
        )
    if any(
        e.get("type") == "payment" and e.get("ask_id") == decision.ask_id for e in ledger.entries()
    ):
        raise PermissionError(f"payment refused: ask {decision.ask_id} is already paid")

    receipt = {
        "receipt_id": f"rcpt-{uuid.uuid4().hex[:12]}",
        "ask_id": decision.ask_id,
        "donor_id": decision.donor_id,
        "nonprofit_id": nonprofit["id"],
        "payee": nonprofit["payment_account_name"],
        "cause": nonprofit["cause"],
        "amount": decision.amount,
        "autonomous": decision.autonomous,
        "timestamp": ledger.now(),
        "mock": True,
    }
    RECEIPTS_DIR.mkdir(parents=True, exist_ok=True)
    (RECEIPTS_DIR / f"{receipt['receipt_id']}.json").write_text(json.dumps(receipt, indent=2))
    ledger.append({"type": "payment", **receipt})
    return receipt
