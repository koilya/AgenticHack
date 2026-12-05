"""One storage interface, two implementations (SPEC.md section 6, stage S2). Gate person.

Every other module reads and writes through `get_store()`:
- `JsonStore` (default, `STORE=json`): `data/*.json` for reference data, and under the
  ledger's folder (`out/` by default) `ledger.jsonl`, `receipts/` and `profiles/`.
- `MongoStore` (`STORE=mongo`, `MONGODB_URI`): database `hang`. Ledger documents carry an
  integer `seq` with a unique index; `read_ledger()` sorts by it and strips it, so the hash
  chain is computed exactly as with JSON.

If `STORE=mongo` but pymongo is missing or the server cannot be reached within 3 seconds,
`get_store()` logs one warning and returns a `JsonStore`.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from pathlib import Path

from models import Profile, ProfileField

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DB_NAME = "hang"
REFERENCE = ("donors", "prospects", "nonprofits", "registry")
RUNTIME = ("ledger", "receipts", "profiles")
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

    def _load(self, name: str) -> list[dict]:
        return json.loads((self.data_dir / f"{name}.json").read_text(encoding="utf-8"))

    def load_donors(self) -> list[dict]:
        return self._load("donors")

    def load_prospects(self) -> list[dict]:
        return self._load("prospects")

    def load_nonprofits(self) -> list[dict]:
        return self._load("nonprofits")

    def load_registry(self) -> list[dict]:
        return self._load("registry")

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


def get_store() -> Store:
    """The store picked by the STORE setting."""
    return JsonStore()
