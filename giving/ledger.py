"""Append-only hash-chained log (SPEC.md section 6).

Each line is one entry plus `prev_hash` and
`entry_hash = sha256(prev_hash + canonical_json(entry))`, where `entry` is the line
without those two keys. Editing, deleting or reordering any line breaks the chain.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from giving import store

LEDGER_PATH = Path(__file__).resolve().parent.parent / "out" / "ledger.jsonl"
GENESIS = "0" * 64
ENTRY_TYPES = {"decision", "approval", "payment", "match_route", "document", "proof"}
_CHAIN_KEYS = ("prev_hash", "entry_hash")


def _store() -> store.Store:
    # Read LEDGER_PATH at call time so tests can point it at a temp file.
    return store.get_store(ledger_path=LEDGER_PATH)


def canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def now() -> str:
    return datetime.now(UTC).isoformat()


def _hash(prev_hash: str, entry: dict) -> str:
    return hashlib.sha256((prev_hash + canonical_json(entry)).encode("utf-8")).hexdigest()


def entries() -> list[dict]:
    """Every line of the ledger, oldest first, including prev_hash and entry_hash."""
    return _store().read_ledger()


def append(entry: dict) -> str:
    """Append one entry and return its hash. Adds a UTC `timestamp` if missing."""
    if entry.get("type") not in ENTRY_TYPES:
        raise ValueError(f"unknown ledger entry type: {entry.get('type')!r}")
    if any(key in entry for key in _CHAIN_KEYS):
        raise ValueError("an entry may not set prev_hash or entry_hash itself")
    entry = {**entry}
    entry.setdefault("timestamp", now())
    existing = entries()
    prev_hash = existing[-1]["entry_hash"] if existing else GENESIS
    entry_hash = _hash(prev_hash, entry)
    _store().append_ledger({**entry, "prev_hash": prev_hash, "entry_hash": entry_hash})
    return entry_hash


def verify_chain() -> bool:
    """Recompute every hash. False on any edit, deletion, reordering or bad line."""
    try:
        lines = entries()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return False
    prev_hash = GENESIS
    for line in lines:
        if not isinstance(line, dict) or line.get("prev_hash") != prev_hash:
            return False
        entry = {k: v for k, v in line.items() if k not in _CHAIN_KEYS}
        if line.get("entry_hash") != _hash(prev_hash, entry):
            return False
        prev_hash = line["entry_hash"]
    return True


def _payments_this_year(donor_id: str) -> list[dict]:
    year = str(datetime.now(UTC).year)
    return [
        e
        for e in entries()
        if e.get("type") == "payment"
        and e.get("donor_id") == donor_id
        and str(e.get("timestamp", "")).startswith(year)
    ]


def spent_this_year(donor_id: str) -> int:
    return sum(e["amount"] for e in _payments_this_year(donor_id))


def autonomous_spent_this_year(donor_id: str) -> int:
    return sum(e["amount"] for e in _payments_this_year(donor_id) if e.get("autonomous"))
