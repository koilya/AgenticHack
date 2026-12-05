"""Stage S1: You.com web warnings (SPEC.md section 6). Gate person.

Searches the web for scam or fraud warnings about an organisation, by name only.
Off unless LIVE_SEARCH=on. Any error, timeout or missing key returns [] silently, so
the charity check always runs offline. A hit can only move a charity to `ask`.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

log = logging.getLogger(__name__)

QUERY_SUFFIX = "scam OR fraud warning"
TIMEOUT_MS = 5000
MAX_RESULTS = 5
WARNING_WORDS = ("scam", "fraud", "fake", "warning", "impersonat")


@dataclass
class WebHit:
    title: str
    url: str
    snippet: str


def build_query(nonprofit_name: str) -> str:
    """The organisation's name plus fixed keywords. Never a person or a mandate field."""
    return f'"{nonprofit_name}" {QUERY_SUFFIX}'


def _client(api_key: str):
    from youdotcom import You  # optional extra: uv sync --extra search

    return You(api_key_auth=api_key, timeout_ms=TIMEOUT_MS)


def _is_warning(name: str, text: str) -> bool:
    text = text.casefold()
    return name.casefold() in text and any(w in text for w in WARNING_WORDS)


def web_warnings(nonprofit_name: str) -> list[WebHit]:
    if os.environ.get("LIVE_SEARCH", "off").strip().lower() != "on":
        return []
    api_key = os.environ.get("YDC_API_KEY", "").strip()
    if not api_key:
        return []
    try:
        response = _client(api_key).search(
            query=build_query(nonprofit_name), count=MAX_RESULTS, timeout_ms=TIMEOUT_MS
        )
        results = (response.results.web or []) if response and response.results else []
    except Exception as exc:  # noqa: BLE001 - any failure means "no signal"
        log.warning("You.com search failed for %r: %s", nonprofit_name, exc)
        return []

    hits = []
    for r in results[:MAX_RESULTS]:
        snippet = " ".join([r.description or "", *(r.snippets or [])]).strip()
        if _is_warning(nonprofit_name, f"{r.title or ''} {snippet}"):
            hits.append(WebHit(title=r.title or "", url=r.url or "", snippet=snippet[:300]))
    return hits
