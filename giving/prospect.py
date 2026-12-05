"""Nonprofit side: rank public prospects (SPEC.md section 6).

Only records with visibility "public" are read; the rest are dropped before anything
else. Every reason cites one public record of its own prospect, and validate_reasons()
drops any reason that does not.

Stage S4: rank_funders() ranks organisations found on the web by giving/funders.py. They
arrive in the same shape as prospects.json (public records with ids like f1-r1) and go
through the same graph path, weights and validate_reasons().
"""

from __future__ import annotations

import os

from models import Prospect, Reason

WEIGHTS = {"gift": 3, "board_seat": 2, "statement": 1}
TOP_N = 3
FUNDER_TOP_N = 5


def public_records(prospect: dict) -> list[dict]:
    return [r for r in prospect.get("records", []) if r.get("visibility") == "public"]


def max_score(prospect: dict) -> int:
    """The most this prospect could score: every scorable public record at the top weight.
    Shown next to the fit score as "score/max"; it does not change any ranking."""
    scorable = [r for r in public_records(prospect) if r.get("type") in WEIGHTS]
    return max(WEIGHTS.values()) * len(scorable)


def validate_reasons(reasons: list[Reason], prospect: dict) -> list[Reason]:
    """Keep only reasons whose source_id is a public record id of this prospect."""
    valid_ids = {r["id"] for r in public_records(prospect)}
    return [r for r in reasons if r.source_id in valid_ids]


def _reason(record: dict) -> Reason:
    return Reason(text=f"{record['text']} ({record['source']})", source_id=record["id"])


def _rank(ranked: list[Prospect], top_n: int = TOP_N) -> list[Prospect]:
    ranked.sort(key=lambda p: (-p.score, p.prospect_id))
    return ranked[:top_n]


def _from_graph(
    nonprofit: dict, prospects: list[dict], dataset: str | None = None, top_n: int = TOP_N
) -> list[Prospect]:
    """Stage S3: candidates from cognee, scored with the same weights. Reasons are built
    from our own public records, never from cognee's text, and validated like any other."""
    from giving import graph_memory

    by_id = {p["id"]: p for p in prospects}
    cited: dict[str, list[Reason]] = {}
    # closest first; S3 searches the default dataset, S4 a nonprofit's funder dataset
    if dataset:
        hits = graph_memory.find_related(nonprofit, dataset)
    else:
        hits = graph_memory.find_related(nonprofit)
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
    return ranked[:top_n]


def find_prospects(nonprofit: dict, prospects: list[dict]) -> list[Prospect]:
    """Rules by default. With PROSPECT_ENGINE=cognee, candidates come from the graph;
    an empty result falls back to the rules."""
    if os.environ.get("PROSPECT_ENGINE", "rules").strip().lower() == "cognee":
        ranked = _from_graph(nonprofit, prospects)
        if ranked:
            return ranked
    return _from_rules(nonprofit, prospects)


def _from_rules(nonprofit: dict, prospects: list[dict], top_n: int = TOP_N) -> list[Prospect]:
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
    return _rank(ranked, top_n)


def rank_funders(
    nonprofit: dict, funders: list[dict], dataset: str | None = None
) -> tuple[list[Prospect], str]:
    """Stage S4: (ranked, engine). The funder graph first when a dataset is given, then the
    rules over the same funders. engine is "graph" or "rules"; ranked has at most
    FUNDER_TOP_N organisations."""
    if dataset:
        ranked = _from_graph(nonprofit, funders, dataset, FUNDER_TOP_N)
        if ranked:
            return ranked, "graph"
    return _from_rules(nonprofit, funders, FUNDER_TOP_N), "rules"
