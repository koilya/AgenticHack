"""Stage S3: cognee graph over public prospect records (SPEC.md section 6). Outreach person.

build_graph(prospects) ingests public records only, one short text each, starting with
the record id in brackets, into one dataset. Givers, mandates and private records are
never ingested (SPEC.md section 2).

find_related(nonprofit) queries with the nonprofit's cause and mission, using cognee's
CHUNKS search: no LLM call, and the stored text comes back unchanged, so the `[pN-rM]`
ids survive. Hits come back closest first; anything farther than MAX_DISTANCE, or without
a parsable id, is discarded. Any error or a 10-second
timeout returns [], and prospect.find_prospects falls back to the rules.

cognee is async only and reads its own settings (LLM_PROVIDER, LLM_API_KEY,
EMBEDDING_PROVIDER, ...) from the environment; see README.md. It is imported lazily so
the offline demo never needs it.
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass

from giving.prospect import public_records

log = logging.getLogger(__name__)

DATASET = "prospect_public_records"
TIMEOUT_SECONDS = 10
TOP_K = 15
# Cosine distance (lower is closer). With all-MiniLM-L6-v2 over these records, real
# matches sit under ~0.70 and unrelated ones at 0.75 or more.
MAX_DISTANCE = 0.72
RECORD_ID = re.compile(r"\[(p\d+)-(r\d+)\]")


@dataclass
class GraphHit:
    prospect_id: str
    record_id: str
    text: str


def record_text(prospect: dict, record: dict) -> str:
    """`[p1-r2] Name: Board member, regional food bank. Cause: hunger. Source: ...`"""
    return (
        f"[{record['id']}] {prospect['name']}: {record['text'].rstrip('.')}. "
        f"Cause: {record.get('cause', '').replace('_', ' ')}. Source: {record.get('source', '')}."
    )


def _cognee():
    import cognee  # optional extra: uv sync --extra graph

    return cognee


def _chunks_type(cognee):
    search_type = getattr(cognee, "SearchType", None)
    if search_type is None:
        from cognee.modules.search.types import SearchType as search_type
    return search_type.CHUNKS


def _run(coro, timeout: float | None):
    """Run one cognee coroutine from sync code."""
    if timeout is None:
        return asyncio.run(coro)
    return asyncio.run(asyncio.wait_for(coro, timeout))


def build_graph(prospects: list[dict]) -> int:
    """Ingest every public record, once. Returns how many records were ingested."""
    texts = [record_text(p, r) for p in prospects for r in public_records(p)]
    if not texts:
        return 0
    cognee = _cognee()

    async def build():
        await cognee.add(texts, dataset_name=DATASET)
        await cognee.cognify(datasets=[DATASET])

    _run(build(), timeout=None)
    return len(texts)


def _chunks(results) -> list[tuple[str, float | None]]:
    """(text, distance) from either search result shape: per-dataset dicts wrapping
    `search_result`, or a bare list of chunk dicts (or strings, with no distance)."""
    chunks = []
    for item in results or []:
        if isinstance(item, dict) and "search_result" in item:
            chunks += _chunks(item["search_result"])
        elif isinstance(item, dict):
            chunks.append((str(item.get("text", "")), item.get("score")))
        elif isinstance(item, str):
            chunks.append((item, None))
        else:
            chunks.append((str(getattr(item, "text", "") or ""), getattr(item, "score", None)))
    return chunks


def _texts(results) -> list[str]:
    """Texts closest first, dropping anything farther than MAX_DISTANCE."""
    chunks = _chunks(results)
    if chunks and all(isinstance(d, int | float) for _, d in chunks):
        chunks.sort(key=lambda c: c[1])
    return [t for t, d in chunks if not isinstance(d, int | float) or d <= MAX_DISTANCE]


def find_related(nonprofit: dict) -> list[GraphHit]:
    query = f"{nonprofit['cause'].replace('_', ' ')}: {nonprofit['mission']}"
    try:
        cognee = _cognee()
        results = _run(
            cognee.search(
                query_text=query,
                query_type=_chunks_type(cognee),
                datasets=[DATASET],
                top_k=TOP_K,
            ),
            timeout=TIMEOUT_SECONDS,
        )
    except Exception as exc:  # noqa: BLE001 - any failure falls back to the rules
        log.warning("cognee search failed, using the rules instead: %s", type(exc).__name__)
        return []

    hits, seen = [], set()
    for text in _texts(results):
        for match in RECORD_ID.finditer(text):
            record_id = f"{match.group(1)}-{match.group(2)}"
            if record_id not in seen:
                seen.add(record_id)
                hits.append(GraphHit(match.group(1), record_id, text))
    return hits
