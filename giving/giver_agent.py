"""Giver side: suggestions and autonomous gifts (SPEC.md section 6). Gate person, stage N4.

suggest() reads what giver agents are given: the nonprofits' receiver profiles as
`profile.to_agent_json` dicts, keyed by nonprofit id, which carry the charity check.
act() runs one suggestion through the gate and pays only an autonomous allow; anything
else waits in the giver's inbox for the human.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

from giving import gate, ledger, matchmaker, pay
from models import Ask, Decision, Suggestion

DATA = Path(__file__).resolve().parent.parent / "data"
TOP_N = 3


def _load(name: str) -> list[dict]:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def _paid_this_year(donor_id: str, ledger_entries: list[dict]) -> set[str]:
    year = str(datetime.now(UTC).year)
    return {
        e["nonprofit_id"]
        for e in ledger_entries
        if e.get("type") == "payment"
        and e.get("donor_id") == donor_id
        and str(e.get("timestamp", "")).startswith(year)
    }


def _why(nonprofit: dict, in_mandate: bool, agent_view: dict) -> str:
    cause = nonprofit["cause"].replace("_", " ")
    fit = f"{cause} is one of your causes" if in_mandate else f"you are open to {cause}"
    check = agent_view["charity_check"]
    statuses = [f["status"] for f in agent_view["fields"].values()]
    verified = statuses.count("verified")
    return (
        f"{fit}; charity check {check['decision']} ({check['score']}/100); "
        f"{verified} of {len(statuses)} profile fields registry-verified"
    )


def suggest(
    donor: dict, nonprofits: list[dict], profiles: dict[str, dict], ledger_entries: list[dict]
) -> list[Suggestion]:
    policy = donor["policy"]
    paid = _paid_this_year(donor["id"], ledger_entries)
    ranked = []
    for nonprofit in nonprofits:
        nid = nonprofit["id"]
        agent_view = profiles.get(nid)
        if agent_view is None or agent_view["charity_check"]["decision"] != "allow":
            continue
        if nid in policy["excluded_nonprofits"] or nid in paid:
            continue
        if nonprofit["cause"] in policy["causes"]:
            in_mandate = True
        elif nonprofit["cause"] in policy["open_to_causes"]:
            in_mandate = False
        else:
            continue
        suggestion = Suggestion(
            nonprofit_id=nid,
            amount=min(nonprofit["ask_amount"], policy["max_per_gift"]),
            why=_why(nonprofit, in_mandate, agent_view),
        )
        ranked.append((0 if in_mandate else 1, nid, suggestion))
    ranked.sort(key=lambda t: (t[0], t[1]))
    return [s for _, _, s in ranked[:TOP_N]]


def act(donor: dict, suggestion: Suggestion) -> Decision:
    nonprofit = next(n for n in _load("nonprofits.json") if n["id"] == suggestion.nonprofit_id)
    ask = Ask(
        id=f"ask-{uuid.uuid4().hex[:12]}",
        nonprofit_id=nonprofit["id"],
        target_kind="giver",
        target_ref=matchmaker.handle_for(donor["id"], nonprofit["id"]),
        amount=suggestion.amount,
        purpose=nonprofit["campaign"],
        reasons=[],
        text=f"Suggested by your agent: {suggestion.why}",
    )
    decision = gate.authorize(
        ask,
        donor,
        nonprofit,
        _load("registry.json"),
        ledger.spent_this_year(donor["id"]),
        ledger.autonomous_spent_this_year(donor["id"]),
    )
    if decision.outcome == "allow" and decision.autonomous:
        pay.pay(decision, nonprofit)
    return decision
