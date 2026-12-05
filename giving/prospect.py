"""Nonprofit side: rank public prospects (SPEC.md section 6).

Only records with visibility "public" are read; the rest are dropped before anything
else. Every reason cites one public record of its own prospect, and validate_reasons()
drops any reason that does not.
"""

from __future__ import annotations

import os

from giving import graph_memory
from models import Prospect, Reason

WEIGHTS = {"gift": 3, "board_seat": 2, "statement": 1}
TOP_N = 3


def public_records(prospect: dict) -> list[dict]:
    return [r for r in prospect.get("records", []) if r.get("visibility") == "public"]


def validate_reasons(reasons: list[Reason], prospect: dict) -> list[Reason]:
    """Keep only reasons whose source_id is a public record id of this prospect."""
    valid_ids = {r["id"] for r in public_records(prospect)}
    return [r for r in reasons if r.source_id in valid_ids]


def find_prospects(nonprofit: dict, prospects: list[dict]) -> list[Prospect]:
    if os.environ.get("PROSPECT_ENGINE", "rules").strip().lower() == "cognee":
        hits = graph_memory.find_related(nonprofit)
        candidates = {h.prospect_id for h in hits}
        ranked = _rank(nonprofit, [p for p in prospects if p["id"] in candidates])
        if ranked:
            return ranked
    return _rank(nonprofit, prospects)


def _rank(nonprofit: dict, prospects: list[dict]) -> list[Prospect]:
    cause = nonprofit["cause"]
    ranked: list[Prospect] = []
    for prospect in prospects:
        records = {r["id"]: r for r in public_records(prospect)}
        reasons = [
            Reason(text=f"{r['text']} ({r['source']})", source_id=r["id"])
            for r in records.values()
            if r.get("cause") == cause and r.get("type") in WEIGHTS
        ]
        reasons = validate_reasons(reasons, prospect)
        score = sum(WEIGHTS[records[r.source_id]["type"]] for r in reasons)
        if score > 0:
            ranked.append(Prospect(prospect_id=prospect["id"], score=score, reasons=reasons))
    ranked.sort(key=lambda p: (-p.score, p.prospect_id))
    return ranked[:TOP_N]
