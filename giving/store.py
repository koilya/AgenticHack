"""Stage S2: JsonStore and MongoStore (SPEC.md section 6). Gate person.

One interface, two implementations. `get_store()` picks by the STORE setting. If
STORE=mongo but MongoDB is unreachable, it logs one warning and returns a JsonStore,
so the demo never breaks. Ledger hashing lives in ledger.py and is the same for both.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUT_DIR = ROOT / "out"
DEFAULT_LEDGER = OUT_DIR / "ledger.jsonl"
DEFAULT_RECEIPTS = OUT_DIR / "receipts"
DEFAULT_PROFILES = OUT_DIR / "profiles"

REFERENCE = ("donors", "prospects", "nonprofits", "registry")
DB_NAME = "hang"
TIMEOUT_MS = 3000


def _read_json(name: str) -> list[dict]:
    return json.loads((DATA_DIR / f"{name}.json").read_text(encoding="utf-8"))


def _line(entry: dict) -> str:
    return json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class Store:
    name = "base"

    def load_donors(self) -> list[dict]:
        return self._load("donors")

    def load_prospects(self) -> list[dict]:
        return self._load("prospects")

    def load_nonprofits(self) -> list[dict]:
        return self._load("nonprofits")

    def load_registry(self) -> list[dict]:
        return self._load("registry")

    def _load(self, name: str) -> list[dict]:  # pragma: no cover - interface
        raise NotImplementedError

    def append_ledger(self, entry: dict) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def read_ledger(self) -> list[dict]:  # pragma: no cover - interface
        raise NotImplementedError

    def save_receipt(self, receipt: dict) -> str:  # pragma: no cover - interface
        raise NotImplementedError

    def list_receipts(self) -> list[dict]:  # pragma: no cover - interface
        raise NotImplementedError

    def save_profile(self, profile: dict) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def load_profile(self, nonprofit_id: str) -> dict | None:  # pragma: no cover - interface
        raise NotImplementedError


class JsonStore(Store):
    """Files on disk: data/*.json for reference data, out/ for everything written."""

    name = "json"

    def __init__(
        self,
        ledger_path: Path = DEFAULT_LEDGER,
        receipts_dir: Path = DEFAULT_RECEIPTS,
        profiles_dir: Path = DEFAULT_PROFILES,
    ):
        self.ledger_path = Path(ledger_path)
        self.receipts_dir = Path(receipts_dir)
        self.profiles_dir = Path(profiles_dir)

    @property
    def label(self) -> str:
        return f"json · {self.ledger_path.name}"

    def _load(self, name: str) -> list[dict]:
        return _read_json(name)

    def append_ledger(self, entry: dict) -> None:
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        with self.ledger_path.open("a", encoding="utf-8") as f:
            f.write(_line(entry) + "\n")

    def read_ledger(self) -> list[dict]:
        if not self.ledger_path.exists():
            return []
        with self.ledger_path.open(encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def save_receipt(self, receipt: dict) -> str:
        self.receipts_dir.mkdir(parents=True, exist_ok=True)
        path = self.receipts_dir / f"{receipt['receipt_id']}.json"
        path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        return str(path)

    def list_receipts(self) -> list[dict]:
        if not self.receipts_dir.exists():
            return []
        return [json.loads(p.read_text()) for p in sorted(self.receipts_dir.glob("*.json"))]

    def save_profile(self, profile: dict) -> None:
        self.profiles_dir.mkdir(parents=True, exist_ok=True)
        path = self.profiles_dir / f"{profile['nonprofit_id']}.json"
        path.write_text(json.dumps(profile, indent=2), encoding="utf-8")

    def load_profile(self, nonprofit_id: str) -> dict | None:
        path = self.profiles_dir / f"{nonprofit_id}.json"
        return json.loads(path.read_text()) if path.exists() else None


def _clean(doc: dict | None) -> dict | None:
    """Drop Mongo's own keys so documents look exactly like the JSON ones."""
    if doc is None:
        return None
    return {k: v for k, v in doc.items() if k not in ("_id", "seq")}


class MongoStore(Store):
    """MongoDB Atlas: one collection per kind, database `hang`."""

    name = "mongo"

    def __init__(self, uri: str, client=None):
        if client is None:
            from pymongo import MongoClient  # optional extra: uv sync --extra mongo

            client = MongoClient(uri, serverSelectionTimeoutMS=TIMEOUT_MS, appname="hand")
            client.admin.command("ping")  # fail now, not mid-demo
        self.db = client[DB_NAME]
        self.db.ledger.create_index("seq", unique=True)
        self.db.receipts.create_index("receipt_id", unique=True)

    @property
    def label(self) -> str:
        return f"mongo · MongoDB Atlas, database '{DB_NAME}'"

    def _load(self, name: str) -> list[dict]:
        docs = [_clean(d) for d in self.db[name].find({}).sort("_order", 1)]
        docs = [{k: v for k, v in d.items() if k != "_order"} for d in docs]
        if not docs:  # not seeded yet: serve the JSON so the app still works
            log.warning("collection %r is empty; run scripts/seed_mongo.py", name)
            return _read_json(name)
        return docs

    def append_ledger(self, entry: dict) -> None:
        last = self.db.ledger.find_one(sort=[("seq", -1)], projection={"seq": 1})
        seq = (last["seq"] + 1) if last else 1
        self.db.ledger.insert_one({**entry, "seq": seq})

    def read_ledger(self) -> list[dict]:
        return [_clean(d) for d in self.db.ledger.find({}).sort("seq", 1)]

    def save_receipt(self, receipt: dict) -> str:
        self.db.receipts.insert_one(dict(receipt))
        return f"mongodb://{DB_NAME}/receipts/{receipt['receipt_id']}"

    def list_receipts(self) -> list[dict]:
        return [_clean(d) for d in self.db.receipts.find({}).sort("timestamp", 1)]

    def save_profile(self, profile: dict) -> None:
        self.db.profiles.replace_one(
            {"nonprofit_id": profile["nonprofit_id"]}, dict(profile), upsert=True
        )

    def load_profile(self, nonprofit_id: str) -> dict | None:
        return _clean(self.db.profiles.find_one({"nonprofit_id": nonprofit_id}))


_mongo_cache: dict[str, Store] = {}


def get_store(
    ledger_path: Path | None = None,
    receipts_dir: Path | None = None,
) -> Store:
    """The active store. Paths only matter for JsonStore (tests point them at tmp dirs)."""
    json_store = JsonStore(ledger_path or DEFAULT_LEDGER, receipts_dir or DEFAULT_RECEIPTS)
    if os.environ.get("STORE", "json").strip().lower() != "mongo":
        return json_store
    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        log.warning("STORE=mongo but MONGODB_URI is empty; using the JSON store")
        return json_store
    if uri not in _mongo_cache:
        try:
            _mongo_cache[uri] = MongoStore(uri)
        except Exception as exc:  # noqa: BLE001 - any failure falls back offline
            log.warning("MongoDB unreachable (%s); using the JSON store", exc)
            _mongo_cache[uri] = None
    return _mongo_cache[uri] or json_store
