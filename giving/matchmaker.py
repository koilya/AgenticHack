"""Platform: anonymous opt-in giver matches (SPEC.md section 6). Outreach person, stage N2.

Nonprofits see only an anonymous handle, a strength and fixed basis phrases. The handle
is an HMAC of donor id + nonprofit id, so it differs per nonprofit and two nonprofits
cannot compare notes. Givers with `match_opt_in: false` are never considered.

route_ask resolves a handle back to the giver inside the platform and screens the ask
through the gate, exactly like any other incoming ask: an autonomous allow is paid,
a hold waits in the giver's inbox, a decline stays quiet. The nonprofit learns nothing
about the outcome. The `match_route` ledger entry carries the handle, never the giver id.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path

from giving import gate, ledger, pay
from models import BASIS_PHRASES, AnonymousMatch, Ask

DATA = Path(__file__).resolve().parent.parent / "data"

CAUSE_POINTS = 3
OPEN_TO_POINTS = 1
PAYMENT_POINTS = 2
PAYMENT_CAP = 4
HIGH_AT = 5
MEDIUM_AT = 3
GIVES, OPEN_TO, HAS_GIVEN = BASIS_PHRASES


def _load(name: str) -> list[dict]:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def _secret() -> bytes:
    secret = os.environ.get("GATE_SECRET")
    if not secret:
        raise RuntimeError("GATE_SECRET is not set: copy .env.example to .env and run with it")
    return secret.encode("utf-8")


def handle_for(donor_id: str, nonprofit_id: str) -> str:
    digest = hmac.new(_secret(), (donor_id + nonprofit_id).encode("utf-8"), hashlib.sha256)
    return "giver-" + digest.hexdigest()[:8]


def _score(donor: dict, cause: str, ledger_entries: list[dict]) -> tuple[int, list[str]]:
    policy = donor["policy"]
    score, basis = 0, []
    if cause in policy["causes"]:
        score += CAUSE_POINTS
        basis.append(GIVES)
    elif cause in policy["open_to_causes"]:
        score += OPEN_TO_POINTS
        basis.append(OPEN_TO)
    prior = sum(
        1
        for e in ledger_entries
        if e.get("type") == "payment"
        and e.get("donor_id") == donor["id"]
        and e.get("cause") == cause
    )
    if prior:
        score += min(PAYMENT_CAP, PAYMENT_POINTS * prior)
        basis.append(HAS_GIVEN)
    return score, basis


def interested_givers(
    nonprofit: dict, donors: list[dict], ledger_entries: list[dict]
) -> list[AnonymousMatch]:
    scored = []
    for donor in donors:
        if donor["policy"].get("match_opt_in") is not True:
            continue
        score, basis = _score(donor, nonprofit["cause"], ledger_entries)
        if score < MEDIUM_AT:
            continue
        strength = "high" if score >= HIGH_AT else "medium"
        handle = handle_for(donor["id"], nonprofit["id"])
        scored.append(
            (score, handle, AnonymousMatch(handle=handle, strength=strength, basis=basis))
        )
    scored.sort(key=lambda t: (-t[0], t[1]))
    return [match for _, _, match in scored]


def _resolve(handle: str, nonprofit_id: str, donors: list[dict]) -> dict:
    for donor in donors:
        if (
            donor["policy"].get("match_opt_in") is True
            and handle_for(donor["id"], nonprofit_id) == handle
        ):
            return donor
    raise LookupError(f"no opted-in giver behind handle {handle!r} for this nonprofit")


def route_ask(handle: str, nonprofit: dict, ask: Ask, donors: list[dict] | None = None) -> None:
    """Place the ask in the giver's inbox. `donors` defaults to data/donors.json; the app
    passes the mandates as edited on screen."""
    if ask.nonprofit_id != nonprofit["id"]:
        raise ValueError(f"ask {ask.id} is for {ask.nonprofit_id}, not {nonprofit['id']}")
    if ask.target_kind != "giver" or ask.target_ref != handle:
        raise ValueError("ask is not addressed to this anonymous handle")
    donor = _resolve(
        handle, nonprofit["id"], donors if donors is not None else _load("donors.json")
    )

    ledger.append(
        {
            "type": "match_route",
            "handle": handle,
            "nonprofit_id": nonprofit["id"],
            "ask_id": ask.id,
            "amount": ask.amount,
        }
    )
    decision = gate.authorize(
        ask,
        donor,
        nonprofit,
        _load("registry.json"),
        ledger.spent_this_year(donor["id"]),
        ledger.autonomous_spent_this_year(donor["id"]),
    )
    if decision.outcome == "allow":
        pay.pay(decision, nonprofit)
