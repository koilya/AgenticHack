"""Nonprofit side: rank public prospects (SPEC.md section 6).

Only records with visibility "public" are read; the rest are dropped before anything
else. Every reason cites one public record of its own prospect, and validate_reasons()
drops any reason that does not.
"""

from __future__ import annotations

import os

from models import Prospect, Reason

WEIGHTS = {"gift": 3, "board_seat": 2, "statement": 1}
TOP_N = 3


def public_records(prospect: dict) -> list[dict]:
    return [r for r in prospect.get("records", []) if r.get("visibility") == "public"]


def validate_reasons(reasons: list[Reason], prospect: dict) -> list[Reason]:
    """Keep only reasons whose source_id is a public record id of this prospect."""
    valid_ids = {r["id"] for r in public_records(prospect)}
    return [r for r in reasons if r.source_id in valid_ids]


def _reason(record: dict) -> Reason:
    return Reason(text=f"{record['text']} ({record['source']})", source_id=record["id"])


def _rank(ranked: list[Prospect]) -> list[Prospect]:
    ranked.sort(key=lambda p: (-p.score, p.prospect_id))
    return ranked[:TOP_N]


def _from_graph(nonprofit: dict, prospects: list[dict]) -> list[Prospect]:
    """Stage S3: candidates from cognee, scored with the same weights. Reasons are built
    from our own public records, never from cognee's text, and validated like any other."""
    from giving import graph_memory

    by_id = {p["id"]: p for p in prospects}
    cited: dict[str, list[Reason]] = {}
    hits = graph_memory.find_related(nonprofit)  # closest first
    position = {}
    for i, hit in enumerate(hits):
        position.setdefault(hit.record_id, i)
    for hit in hits:
        prospect = by_id.get(hit.prospect_id)
        if prospect is None:
            continue
        records = {r["id"]: r for r in public_records(prospect)}
        record = records.get(hit.record_id, {"id": hit.record_id, "text": "", "source": ""})
        cited.setdefault(hit.prospect_id, []).append(_reason(record))

    ranked, closest = [], {}
    for pid, reasons in cited.items():
        prospect = by_id[pid]
        records = {r["id"]: r for r in public_records(prospect)}
        valid = {r.source_id: r for r in validate_reasons(reasons, prospect)}
        valid = {k: r for k, r in valid.items() if records[k].get("type") in WEIGHTS}
        score = sum(WEIGHTS[records[k]["type"]] for k in valid)
        if score > 0:
            ranked.append(Prospect(prospect_id=pid, score=score, reasons=list(valid.values())))
            closest[pid] = min(position[k] for k in valid)
    # Ties go to the prospect with the closer graph match, then the id.
    ranked.sort(key=lambda p: (-p.score, closest[p.prospect_id], p.prospect_id))
    return ranked[:TOP_N]


def find_prospects(nonprofit: dict, prospects: list[dict]) -> list[Prospect]:
    """Rules by default. With PROSPECT_ENGINE=cognee, candidates come from the graph;
    an empty result falls back to the rules."""
    if os.environ.get("PROSPECT_ENGINE", "rules").strip().lower() == "cognee":
        ranked = _from_graph(nonprofit, prospects)
        if ranked:
            return ranked
    return _from_rules(nonprofit, prospects)


def _from_rules(nonprofit: dict, prospects: list[dict]) -> list[Prospect]:
    cause = nonprofit["cause"]
    ranked: list[Prospect] = []
    for prospect in prospects:
        records = {r["id"]: r for r in public_records(prospect)}
        reasons = [
            _reason(r)
            for r in records.values()
            if r.get("cause") == cause and r.get("type") in WEIGHTS
        ]
        reasons = validate_reasons(reasons, prospect)
        score = sum(WEIGHTS[records[r.source_id]["type"]] for r in reasons)
        if score > 0:
            ranked.append(Prospect(prospect_id=prospect["id"], score=score, reasons=reasons))
    return _rank(ranked)
