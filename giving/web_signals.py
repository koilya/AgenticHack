"""Stage S1: You.com web warnings (SPEC.md section 6). Gate person.

web_warnings(nonprofit_name) searches the web for scam or fraud warnings about an
organisation. Only the organisation's name and fixed keywords go into the query; never a
person's name or any giver or prospect field (SPEC.md section 2).

Off unless LIVE_SEARCH=on. Any error, timeout or missing key returns [] silently, so the
charity check never fails because of the web. Results are cached per name for the life
of the process, so the UI does not search on every rerun.

You.com Python SDK (`youdotcom` 3.x): `You(api_key_auth=..., timeout_ms=...)` and
`you.search(query=..., count=...)`. Since 3.6 a bare search asks for paid "highlights";
`knowledge=None, extraction=None` keeps the plain snippets response.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

QUERY_SUFFIX = "scam OR fraud warning"
KEYWORDS = ("scam", "fraud", "fake", "warning", "impersonat")
MAX_RESULTS = 5
TIMEOUT_MS = 5000

_CACHE: dict[str, list[WebHit]] = {}


@dataclass
class WebHit:
    title: str
    url: str
    snippet: str


def build_query(nonprofit_name: str) -> str:
    return f"{nonprofit_name.strip()} {QUERY_SUFFIX}"


def _search(query: str) -> list:
    """Raw web results from You.com, at most MAX_RESULTS. Raises on any failure."""
    from youdotcom import You  # optional extra: uv sync --extra search

    key = os.environ.get("YDC_API_KEY", "").strip()
    if not key:
        raise RuntimeError("YDC_API_KEY is not set")
    with You(api_key_auth=key, timeout_ms=TIMEOUT_MS) as you:
        response = you.search(
            query=query,
            count=MAX_RESULTS,
            knowledge=None,
            extraction=None,
            timeout_ms=TIMEOUT_MS,
        )
    results = getattr(response, "results", None)
    return list((getattr(results, "web", None) if results else None) or [])[:MAX_RESULTS]


def _snippet(result) -> str:
    snippets = getattr(result, "snippets", None) or []
    return (snippets[0] if snippets else None) or getattr(result, "description", None) or ""


def web_warnings(nonprofit_name: str) -> list[WebHit]:
    if os.environ.get("LIVE_SEARCH", "off").strip().lower() != "on":
        return []
    if nonprofit_name in _CACHE:
        return list(_CACHE[nonprofit_name])
    try:
        results = _search(build_query(nonprofit_name))
    except Exception:  # noqa: BLE001 - errors, timeouts and missing keys all mean "no signal"
        return []

    name = nonprofit_name.casefold().strip()
    hits = []
    for result in results[:MAX_RESULTS]:
        title = getattr(result, "title", None) or ""
        snippet = _snippet(result)
        text = f"{title} {snippet}".casefold()
        if name in text and any(k in text for k in KEYWORDS):
            hits.append(
                WebHit(title=title, url=getattr(result, "url", None) or "", snippet=snippet)
            )
    _CACHE[nonprofit_name] = hits
    return list(hits)
