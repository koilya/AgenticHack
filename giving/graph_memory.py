"""Stage S3: cognee graph over public prospect records (SPEC.md section 6). Outreach person.

build_graph(prospects) ingests public records only, one short text each, starting with
the record id in brackets, into one dataset. Givers, mandates and private records are
never ingested (SPEC.md section 2).

find_related(nonprofit) queries with the nonprofit's cause and mission:
1. Graph search (GRAPH_COMPLETION): Claude reads the knowledge graph built from the
   records and answers with the ids of the relevant records, most relevant first. This
   follows links such as shared organisations and related causes.
2. If that fails or names no ids, a similarity search (CHUNKS): no LLM call, the stored
   texts come back closest first, and anything farther than MAX_DISTANCE is dropped.
3. If that also finds nothing, prospect.find_prospects falls back to the rules.
Only `[pN-rM]` ids are taken from cognee. They are pointers: the prospect ranker rebuilds
every reason from our own public records and drops any id that is not one of them, so an
invented or private id never reaches a nonprofit. Each step has a 10-second timeout, and
answers are cached per query for the life of the process.

cognee's session memory is switched off (CACHING=false): otherwise earlier questions and
answers are fed into later searches, so one nonprofit's results would colour another's.

Stage S4: the funder pipeline (giving/funders.py) builds one dataset per nonprofit,
`funders_<nid>`, from organisations found on the web, with record ids like `[f1-r1]`.
build_graph(..., dataset=..., reset=True) forgets that dataset first, so a rerun replaces
it; find_related(..., dataset=...) searches it the same way. The defaults are the S3
dataset and behaviour.

cognee is async only and reads its own settings (LLM_PROVIDER, LLM_API_KEY,
EMBEDDING_PROVIDER, ...) from the environment; see README.md. It is imported lazily so
the offline demo never needs it.
"""

from __future__ import annotations

import asyncio
import logging
import os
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
RECORD_ID = re.compile(r"\[([pf]\d+)-(r\d+)\]")  # p: invented prospects, f: S4 funders
GRAPH_PROMPT = (
    "You match a nonprofit to potential donors using a knowledge graph built from public "
    "records. Each record's text starts with its id in square brackets, like [p5-r1]. "
    "Return only the ids of records that connect a person or organisation to the "
    "nonprofit's cause or "
    "mission, directly or through a shared organisation or related cause, one per line, "
    "most relevant first. Output only ids in square brackets. Never invent an id."
)

_CACHE: dict[tuple[str, str], list[GraphHit]] = {}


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
    # Session memory off before cognee reads its settings; see the module docstring.
    os.environ.setdefault("CACHING", "false")
    import cognee  # optional extra: uv sync --extra graph

    return cognee


def _search_type(cognee, name: str):
    search_type = getattr(cognee, "SearchType", None)
    if search_type is None:
        from cognee.modules.search.types import SearchType as search_type
    return getattr(search_type, name)


def _run(coro, timeout: float | None):
    """Run one cognee coroutine from sync code."""
    if timeout is None:
        return asyncio.run(coro)
    return asyncio.run(asyncio.wait_for(coro, timeout))


def build_graph(prospects: list[dict], dataset: str = DATASET, reset: bool = False) -> int:
    """Ingest every public record. Returns how many records were ingested. With `reset`,
    the dataset is forgotten first (a missing dataset is fine) and its cached answers
    dropped, so the graph holds only these records."""
    texts = [record_text(p, r) for p in prospects for r in public_records(p)]
    if not texts:
        return 0
    cognee = _cognee()

    async def build():
        if reset:
            try:
                await cognee.forget(dataset=dataset)
            except Exception as exc:  # noqa: BLE001 - nothing to forget on a first run
                log.info("cognee forget %r skipped: %s", dataset, type(exc).__name__)
        await cognee.add(texts, dataset_name=dataset)
        await cognee.cognify(datasets=[dataset])

    _run(build(), timeout=None)
    if reset:
        for key in [k for k in _CACHE if k[0] == dataset]:
            del _CACHE[key]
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


def _hits(texts: list[str]) -> list[GraphHit]:
    hits, seen = [], set()
    for text in texts:
        for match in RECORD_ID.finditer(text):
            record_id = f"{match.group(1)}-{match.group(2)}"
            if record_id not in seen:
                seen.add(record_id)
                hits.append(GraphHit(match.group(1), record_id, text))
    return hits


def _graph_search(cognee, query: str, dataset: str) -> list[GraphHit]:
    results = _run(
        cognee.search(
            query_text=query,
            query_type=_search_type(cognee, "GRAPH_COMPLETION"),
            datasets=[dataset],
            system_prompt=GRAPH_PROMPT,
        ),
        timeout=TIMEOUT_SECONDS,
    )
    return _hits([text for text, _ in _chunks(results)])  # answer order is relevance order


def _similarity_search(cognee, query: str, dataset: str) -> list[GraphHit]:
    results = _run(
        cognee.search(
            query_text=query,
            query_type=_search_type(cognee, "CHUNKS"),
            datasets=[dataset],
            top_k=TOP_K,
        ),
        timeout=TIMEOUT_SECONDS,
    )
    return _hits(_texts(results))


def find_related(nonprofit: dict, dataset: str = DATASET) -> list[GraphHit]:
    query = f"{nonprofit['cause'].replace('_', ' ')}: {nonprofit['mission']}"
    if (dataset, query) in _CACHE:
        return list(_CACHE[(dataset, query)])
    try:
        cognee = _cognee()
    except Exception as exc:  # noqa: BLE001 - not installed or misconfigured: use the rules
        log.warning("cognee unavailable, using the rules instead: %s", type(exc).__name__)
        return []

    for step in (_graph_search, _similarity_search):
        try:
            hits = step(cognee, query, dataset)
        except Exception as exc:  # noqa: BLE001 - try the next step
            log.warning("cognee %s failed: %s", step.__name__.strip("_"), type(exc).__name__)
            continue
        if hits:
            _CACHE[(dataset, query)] = hits
            return list(hits)
    return []
