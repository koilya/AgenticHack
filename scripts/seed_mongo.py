"""Stage S2: reload reference collections from data/*.json; --reset also clears runtime data.

Runtime data is the ledger, receipts, profiles and sign-ups; reseeding alone keeps it.

Run with: uv sync --extra mongo && uv run --env-file .env python scripts/seed_mongo.py [--reset]
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from giving.store import REFERENCE, RUNTIME, JsonStore, MongoStore


def seed(mongo: MongoStore, reset: bool = False) -> dict[str, int]:
    source = JsonStore()
    counts = {}
    for name in REFERENCE:
        docs = source.load_data_file(name)
        mongo.db[name].delete_many({})
        mongo.db[name].insert_many(docs)
        counts[name] = len(docs)
    if reset:
        for name in RUNTIME:
            mongo.db[name].delete_many({})
            counts[name] = 0
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--reset", action="store_true", help="also clear ledger, receipts, profiles and sign-ups"
    )
    args = parser.parse_args(argv)
    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        print("MONGODB_URI is not set. Put it in .env and run with uv run --env-file .env.")
        return 1
    counts = seed(MongoStore(uri), reset=args.reset)
    for name, count in counts.items():
        print(f"{name}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
