"""Stage S2: reload reference collections from data/*.json; --reset also clears ledger, receipts, profiles.

Run:  uv run --env-file .env python scripts/seed_mongo.py [--reset]
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from giving import store


def main() -> int:
    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        print("MONGODB_URI is not set. Put your Atlas connection string in .env.")
        return 1
    db = store.MongoStore(uri).db
    for name in store.REFERENCE:
        docs = json.loads((store.DATA_DIR / f"{name}.json").read_text(encoding="utf-8"))
        db[name].delete_many({})
        db[name].insert_many([{**d, "_order": i} for i, d in enumerate(docs)])
        print(f"{name}: {len(docs)} documents")
    if "--reset" in sys.argv:
        for name in ("ledger", "receipts", "profiles"):
            db[name].delete_many({})
        print("ledger, receipts and profiles cleared")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
