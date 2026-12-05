"""Giver side: screen an ask against the giver's mandate (SPEC.md section 6).

Deterministic, no LLM. Rules run in the spec's order; a decline returns at once.
"""

from __future__ import annotations

from models import Ask, PolicyResult


def _money(amount: float) -> str:
    return f"${amount:,.0f}"


def _decline(reason: str) -> PolicyResult:
    return PolicyResult(decision="decline", tags=[], reasons=[reason])


def screen_ask(
    ask: Ask,
    nonprofit: dict,
    policy: dict,
    spent_this_year: int,
    autonomous_spent_this_year: int,
) -> PolicyResult:
    amount = ask.amount
    tags: list[str] = []
    reasons: list[str] = []

    # 1. Excluded nonprofit, or over the yearly budget.
    if nonprofit["id"] in policy["excluded_nonprofits"]:
        return _decline(f"{nonprofit['name']} is on your excluded list")
    if spent_this_year + amount > policy["annual_budget"]:
        return _decline(
            f"{_money(spent_this_year)} spent this year + {_money(amount)} would exceed "
            f"your {_money(policy['annual_budget'])} budget"
        )

    # 2. Cause.
    cause = nonprofit["cause"]
    if cause in policy["causes"]:
        reasons.append(f"{cause} is one of your causes")
    elif cause in policy["open_to_causes"]:
        tags.append("new_interest")
        reasons.append(f"{cause} is a cause you are open to, not yet one of yours")
    else:
        return _decline(f"{cause} is outside your causes")

    # 3. Amount against the cap.
    cap = policy["max_per_gift"]
    near_miss_limit = cap * (1 + policy["near_miss_pct"] / 100)
    if amount <= cap:
        reasons.append(f"{_money(amount)} is within your {_money(cap)} cap per gift")
    elif amount <= near_miss_limit:
        tags.append("slightly_over")
        reasons.append(
            f"{_money(amount)} is {(amount - cap) / cap:.0%} over your {_money(cap)} cap per gift"
        )
    else:
        return _decline(
            f"{_money(amount)} is more than {policy['near_miss_pct']}% over your "
            f"{_money(cap)} cap per gift"
        )

    # 4. Anything surfaced goes to the human.
    if tags:
        return PolicyResult(decision="ask_human", tags=tags, reasons=reasons)

    # 5. Autonomous only under the ceiling and inside the pot.
    pot = policy["annual_budget"] * policy["autonomous_pct"] / 100
    under_ceiling = amount < policy["auto_approve_under"]
    inside_pot = autonomous_spent_this_year + amount <= pot
    if under_ceiling and inside_pot:
        reasons.append(
            f"under your {_money(policy['auto_approve_under'])} autonomous ceiling, and "
            f"{_money(pot - autonomous_spent_this_year)} left in the autonomous pot"
        )
        return PolicyResult(decision="accept", tags=["autonomous"], reasons=reasons)

    # 6. Otherwise the human approves.
    if not under_ceiling:
        reasons.append(
            f"{_money(amount)} is at or above your "
            f"{_money(policy['auto_approve_under'])} autonomous ceiling"
        )
    else:
        reasons.append(
            f"only {_money(max(0, pot - autonomous_spent_this_year))} left in the "
            f"{_money(pot)} autonomous pot"
        )
    return PolicyResult(decision="ask_human", tags=["needs_approval"], reasons=reasons)
