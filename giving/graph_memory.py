"""Stage S3: cognee graph over public prospect records (SPEC.md section 6). Outreach person.

Only public records are ever ingested, one short text each, starting with its id in
brackets. Givers, mandates and private records never reach cognee. Search results are
trusted only for the `[pN-rM]` ids they contain; prospect.py still validates every
reason. Any error or timeout returns [] and the ranker falls back to rules.
"""

from __future__ import annotations

import asyncio
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass

log = logging.getLogger(__name__)

DATASET = "prospect_public_records"
TIMEOUT_S = 10
RECORD_ID = re.compile(r"\[(p\d+)-(r\d+)\]")


@dataclass
class GraphHit:
    prospect_id: str
    record_id: str
    text: str


def _run(coro_factory, timeout: float | None = TIMEOUT_S):
    """Run cognee's async calls from sync code, in a fresh thread and event loop."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(coro_factory())).result(timeout=timeout)


def record_texts(prospects: list[dict]) -> list[str]:
    """One line per public record. Private records are dropped before anything else."""
    texts = []
    for p in prospects:
        for r in p.get("records", []):
            if r.get("visibility") != "public":
                continue
            texts.append(
                f"[{r['id']}] {p['name']}: {r['text']}. Cause: {r.get('cause')}. "
                f"Source: {r.get('source')}."
            )
    return texts


def _add_and_cognify(texts: list[str]):
    import cognee  # optional extra: uv sync --extra graph

    async def go():
        await cognee.add(texts, dataset_name=DATASET)
        await cognee.cognify(datasets=[DATASET])

    return go


def build_graph(prospects: list[dict]) -> int:
    texts = record_texts(prospects)
    _run(_add_and_cognify(texts), timeout=None)  # one-off script: no timeout
    return len(texts)


def _search(query: str) -> list:
    import cognee
    from cognee import SearchType

    async def go():
        return await cognee.search(
            query_text=query, query_type=SearchType.CHUNKS, datasets=[DATASET], top_k=15
        )

    return _run(go)


def find_related(nonprofit: dict) -> list[GraphHit]:
    query = f"{nonprofit['cause']}: {nonprofit['mission']}"
    try:
        results = _search(query) or []
    except (Exception, FutureTimeout) as exc:  # noqa: BLE001 - fall back to rules
        log.warning("cognee search failed, using rules: %s", exc)
        return []
    hits, seen = [], set()
    for result in results:
        text = str(result)
        for m in RECORD_ID.finditer(text):
            record_id = f"{m.group(1)}-{m.group(2)}"
            if record_id not in seen:
                seen.add(record_id)
                hits.append(GraphHit(prospect_id=m.group(1), record_id=record_id, text=text))
    return hits
