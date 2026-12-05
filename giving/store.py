"""One storage interface, two implementations (SPEC.md section 6, stage S2). Gate person.

Every other module reads and writes through `get_store()`:
- `JsonStore` (default, `STORE=json`): `data/*.json` for reference data, and under the
  ledger's folder (`out/` by default) `ledger.jsonl`, `receipts/`, `profiles/` and
  `signups/` (nonprofits and givers who signed up in the web UI).
- `MongoStore` (`STORE=mongo`, `MONGODB_URI`): database `hang`. Ledger documents carry an
  integer `seq` with a unique index; `read_ledger()` sorts by it and strips it, so the hash
  chain is computed exactly as with JSON. Sign-ups go to `signup_nonprofits` and
  `signup_donors`, so reseeding the reference collections keeps them.

Sign-ups are appended after the reference data by `load_nonprofits()` and `load_donors()`,
so every module sees them. `data/*.json` is never written.

If `STORE=mongo` but pymongo is missing or the server cannot be reached within 3 seconds,
`get_store()` logs one warning and returns a `JsonStore`.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict
from pathlib import Path

from models import Profile, ProfileField

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DB_NAME = "hang"
REFERENCE = ("donors", "prospects", "nonprofits", "registry")
SIGNUPS = {"nonprofits": "signup_nonprofits", "donors": "signup_donors"}
RUNTIME = ("ledger", "receipts", "profiles", *SIGNUPS.values())
SERVER_TIMEOUT_MS = 3000


def profile_to_dict(profile: Profile) -> dict:
    return asdict(profile)


def profile_from_dict(doc: dict) -> Profile:
    return Profile(
        nonprofit_id=doc["nonprofit_id"],
        fields={name: ProfileField(**f) for name, f in doc["fields"].items()},
        documents=list(doc.get("documents", [])),
        proofs=list(doc.get("proofs", [])),
    )


class Store:
    """The interface. See JsonStore and MongoStore."""

    name = "base"

    def load_donors(self) -> list[dict]:
        raise NotImplementedError

    def load_prospects(self) -> list[dict]:
        raise NotImplementedError

    def load_nonprofits(self) -> list[dict]:
        raise NotImplementedError

    def load_registry(self) -> list[dict]:
        raise NotImplementedError

    def append_ledger(self, entry: dict) -> None:
        raise NotImplementedError

    def read_ledger(self) -> list[dict]:
        raise NotImplementedError

    def save_receipt(self, receipt: dict) -> str:
        raise NotImplementedError

    def list_receipts(self) -> list[dict]:
        raise NotImplementedError

    def save_profile(self, profile: Profile) -> None:
        raise NotImplementedError

    def load_profile(self, nonprofit_id: str) -> Profile | None:
        raise NotImplementedError

    def add_nonprofit(self, nonprofit: dict) -> None:
        """A nonprofit that signed up. Returned by load_nonprofits() from then on."""
        raise NotImplementedError

    def add_donor(self, donor: dict) -> None:
        """A giver who signed up. Returned by load_donors() from then on."""
        raise NotImplementedError


class JsonStore(Store):
    name = "json"

    def __init__(
        self,
        data_dir: Path = DATA_DIR,
        ledger_path: Path | None = None,
        receipts_dir: Path | None = None,
    ):
        self.data_dir = Path(data_dir)
        self._ledger_path = ledger_path
        self._receipts_dir = receipts_dir

    # Defaults are read at call time from ledger.LEDGER_PATH and pay.RECEIPTS_DIR, so
    # code and tests that point those somewhere else keep working.
    @property
    def ledger_path(self) -> Path:
        if self._ledger_path is not None:
            return Path(self._ledger_path)
        from giving import ledger

        return Path(ledger.LEDGER_PATH)

    @property
    def receipts_dir(self) -> Path:
        if self._receipts_dir is not None:
            return Path(self._receipts_dir)
        from giving import pay

        return Path(pay.RECEIPTS_DIR)

    @property
    def profiles_dir(self) -> Path:
        return self.ledger_path.parent / "profiles"

    @property
    def signups_dir(self) -> Path:
        return self.ledger_path.parent / "signups"

    def load_data_file(self, name: str) -> list[dict]:
        """One reference file from data/, without sign-ups (what seed_mongo copies)."""
        return json.loads((self.data_dir / f"{name}.json").read_text(encoding="utf-8"))

    def _signups(self, name: str) -> list[dict]:
        path = self.signups_dir / f"{name}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []

    def _add_signup(self, name: str, doc: dict) -> None:
        self.signups_dir.mkdir(parents=True, exist_ok=True)
        path = self.signups_dir / f"{name}.json"
        path.write_text(json.dumps([*self._signups(name), doc], indent=2), encoding="utf-8")

    def load_donors(self) -> list[dict]:
        return self.load_data_file("donors") + self._signups("donors")

    def load_prospects(self) -> list[dict]:
        return self.load_data_file("prospects")

    def load_nonprofits(self) -> list[dict]:
        return self.load_data_file("nonprofits") + self._signups("nonprofits")

    def load_registry(self) -> list[dict]:
        return self.load_data_file("registry")

    def add_nonprofit(self, nonprofit: dict) -> None:
        self._add_signup("nonprofits", nonprofit)

    def add_donor(self, donor: dict) -> None:
        self._add_signup("donors", donor)

    def append_ledger(self, entry: dict) -> None:
        from giving.ledger import canonical_json

        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        with self.ledger_path.open("a", encoding="utf-8") as f:
            f.write(canonical_json(entry) + "\n")

    def read_ledger(self) -> list[dict]:
        if not self.ledger_path.exists():
            return []
        with self.ledger_path.open(encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def save_receipt(self, receipt: dict) -> str:
        self.receipts_dir.mkdir(parents=True, exist_ok=True)
        path = self.receipts_dir / f"{receipt['receipt_id']}.json"
        path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        return receipt["receipt_id"]

    def list_receipts(self) -> list[dict]:
        if not self.receipts_dir.exists():
            return []
        receipts = [
            json.loads(p.read_text(encoding="utf-8")) for p in self.receipts_dir.glob("*.json")
        ]
        return sorted(receipts, key=lambda r: (r.get("timestamp", ""), r["receipt_id"]))

    def save_profile(self, profile: Profile) -> None:
        self.profiles_dir.mkdir(parents=True, exist_ok=True)
        path = self.profiles_dir / f"{profile.nonprofit_id}.json"
        path.write_text(json.dumps(profile_to_dict(profile), indent=2), encoding="utf-8")

    def load_profile(self, nonprofit_id: str) -> Profile | None:
        path = self.profiles_dir / f"{nonprofit_id}.json"
        if not path.exists():
            return None
        return profile_from_dict(json.loads(path.read_text(encoding="utf-8")))


def _strip(doc: dict | None, *extra: str) -> dict | None:
    if doc is None:
        return None
    return {k: v for k, v in doc.items() if k != "_id" and k not in extra}


class MongoStore(Store):
    name = "mongo"
    DUPLICATE_KEY = 11000

    def __init__(self, uri: str | None = None, client=None, db_name: str = DB_NAME):
        if client is None:
            from pymongo import MongoClient  # optional extra: uv sync --extra mongo

            client = MongoClient(uri, serverSelectionTimeoutMS=SERVER_TIMEOUT_MS)
        client.admin.command("ping")  # fail fast if the server is unreachable
        self.client = client
        self.db = client[db_name]
        self.db["ledger"].create_index("seq", unique=True)

    def is_seeded(self) -> bool:
        return all(self.db[name].count_documents({}) > 0 for name in REFERENCE)

    def _load(self, name: str) -> list[dict]:
        # _id grows with insertion, so this is the order of data/*.json when seeded.
        return [_strip(d) for d in self.db[name].find({}).sort("_id", 1)]

    def load_donors(self) -> list[dict]:
        return self._load("donors") + self._load(SIGNUPS["donors"])

    def load_prospects(self) -> list[dict]:
        return self._load("prospects")

    def load_nonprofits(self) -> list[dict]:
        return self._load("nonprofits") + self._load(SIGNUPS["nonprofits"])

    def load_registry(self) -> list[dict]:
        return self._load("registry")

    def add_nonprofit(self, nonprofit: dict) -> None:
        self.db[SIGNUPS["nonprofits"]].insert_one(dict(nonprofit))

    def add_donor(self, donor: dict) -> None:
        self.db[SIGNUPS["donors"]].insert_one(dict(donor))

    def append_ledger(self, entry: dict) -> None:
        for _ in range(5):
            last = self.db["ledger"].find_one({}, sort=[("seq", -1)])
            seq = (last["seq"] + 1) if last else 1
            try:
                self.db["ledger"].insert_one({**entry, "seq": seq})
                return
            except Exception as exc:
                if getattr(exc, "code", None) != self.DUPLICATE_KEY:
                    raise
        raise RuntimeError("could not append to the ledger: too many concurrent writers")

    def read_ledger(self) -> list[dict]:
        return [_strip(d, "seq") for d in self.db["ledger"].find({}).sort("seq", 1)]

    def save_receipt(self, receipt: dict) -> str:
        self.db["receipts"].insert_one(dict(receipt))
        return receipt["receipt_id"]

    def list_receipts(self) -> list[dict]:
        return [_strip(d) for d in self.db["receipts"].find({}).sort("_id", 1)]

    def save_profile(self, profile: Profile) -> None:
        doc = profile_to_dict(profile)
        self.db["profiles"].replace_one({"nonprofit_id": profile.nonprofit_id}, doc, upsert=True)

    def load_profile(self, nonprofit_id: str) -> Profile | None:
        doc = _strip(self.db["profiles"].find_one({"nonprofit_id": nonprofit_id}))
        return profile_from_dict(doc) if doc else None


_MONGO: dict[str, MongoStore | None] = {}  # one connection attempt per URI


def _connect(uri: str) -> MongoStore:
    if not uri:
        raise RuntimeError("MONGODB_URI is not set")
    store = MongoStore(uri)
    if not store.is_seeded():
        raise RuntimeError("database is empty: run scripts/seed_mongo.py first")
    return store


def get_store() -> Store:
    """The store picked by the STORE setting, falling back to JSON if Mongo is unavailable."""
    if os.environ.get("STORE", "json").strip().lower() == "mongo":
        uri = os.environ.get("MONGODB_URI", "").strip()
        if uri not in _MONGO:
            try:
                _MONGO[uri] = _connect(uri)
            except Exception as exc:  # noqa: BLE001 - any failure falls back offline
                # Never log the URI: it can carry credentials.
                reason = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
                log.warning("STORE=mongo is unavailable (%s); using JSON files instead", reason)
                _MONGO[uri] = None
        if _MONGO[uri] is not None:
            return _MONGO[uri]
    return JsonStore()
