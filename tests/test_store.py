"""Tests for giving/store.py (SPEC.md sections 6 and 9, stage S2).

Contract tests run against JsonStore always, against MongoStore with an in-memory fake
client always, and against a real MongoDB only when MONGODB_URI is set (database
`hang_test`, dropped afterwards).
"""

import copy
import itertools
import json
import logging
import os
import sys
from pathlib import Path

import pytest

from giving import ledger, pay, store
from giving.store import JsonStore, MongoStore
from models import Profile, ProfileField

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "scripts"))
import seed_mongo

# --- a small in-memory stand-in for pymongo ----------------------------------------------


class DuplicateKeyError(Exception):
    code = 11000


class FakeCursor:
    def __init__(self, docs):
        self.docs = docs

    def sort(self, key, direction=1):
        self.docs.sort(key=lambda d: d.get(key), reverse=direction < 0)
        return self

    def __iter__(self):
        return iter(copy.deepcopy(self.docs))


class FakeCollection:
    _ids = itertools.count(1)

    def __init__(self):
        self.docs, self.unique = [], set()

    def _match(self, flt):
        return [d for d in self.docs if all(d.get(k) == v for k, v in (flt or {}).items())]

    def create_index(self, key, unique=False):
        if unique:
            self.unique.add(key)

    def insert_one(self, doc):
        for key in self.unique:
            if any(d.get(key) == doc.get(key) for d in self.docs):
                raise DuplicateKeyError(key)
        doc["_id"] = next(self._ids)  # pymongo mutates the dict it is given
        self.docs.append(copy.deepcopy(doc))

    def insert_many(self, docs):
        for doc in docs:
            self.insert_one(doc)

    def find(self, flt=None):
        return FakeCursor(list(self._match(flt)))

    def find_one(self, flt=None, sort=None):
        cursor = self.find(flt)
        if sort:
            cursor.sort(*sort[0])
        return next(iter(cursor), None)

    def replace_one(self, flt, doc, upsert=False):
        self.docs = [d for d in self.docs if d not in self._match(flt)]
        self.insert_one(copy.deepcopy(doc))

    def delete_many(self, flt):
        matched = self._match(flt)
        self.docs = [d for d in self.docs if d not in matched]

    def count_documents(self, flt):
        return len(self._match(flt))


class FakeDB(dict):
    def __missing__(self, name):
        self[name] = FakeCollection()
        return self[name]


class FakeClient(dict):
    class admin:
        @staticmethod
        def command(name):
            assert name == "ping"

    def __missing__(self, name):
        self[name] = FakeDB()
        return self[name]


# --- fixtures ------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("GATE_SECRET", "test-secret")
    monkeypatch.setattr(ledger, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    monkeypatch.setattr(pay, "RECEIPTS_DIR", tmp_path / "receipts")
    monkeypatch.setattr(store, "_MONGO", {})
    return tmp_path


def fake_mongo() -> MongoStore:
    mongo = MongoStore(client=FakeClient())
    seed_mongo.seed(mongo)
    return mongo


def real_mongo():
    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        pytest.skip("MONGODB_URI not set")
    pytest.importorskip("pymongo")
    mongo = MongoStore(uri, db_name="hang_test")
    seed_mongo.seed(mongo, reset=True)
    return mongo


@pytest.fixture(params=["json", "mongo-fake", "mongo-real"])
def any_store(request, monkeypatch):
    if request.param == "json":
        s = JsonStore()
    elif request.param == "mongo-fake":
        s = fake_mongo()
    else:
        s = real_mongo()
        request.addfinalizer(lambda: s.client.drop_database("hang_test"))
    monkeypatch.setattr(store, "get_store", lambda: s)
    monkeypatch.setattr(ledger, "get_store", lambda: s)
    monkeypatch.setattr(pay, "get_store", lambda: s)
    return s


def json_file(name):
    return json.loads((DATA / f"{name}.json").read_text())


# --- the contract ----------------------------------------------------------------------------


@pytest.mark.parametrize("name", store.REFERENCE)
def test_loads_match_the_json(any_store, name):
    assert getattr(any_store, f"load_{name}")() == json_file(name)


def test_ledger_order_and_chain_survive_a_round_trip(any_store):
    hashes = [ledger.append({"type": "proof", "n": i}) for i in range(5)]
    entries = any_store.read_ledger()
    assert [e["n"] for e in entries] == list(range(5))
    assert [e["entry_hash"] for e in entries] == hashes
    assert ledger.verify_chain()


def test_no_internal_keys_leak(any_store):
    ledger.append({"type": "proof", "n": 1})
    any_store.save_receipt({"receipt_id": "r1", "amount": 5})
    any_store.save_profile(Profile("n1", {"ein": ProfileField("83-4200562", "verified", "x")}))
    loaded = [
        *any_store.read_ledger(),
        *any_store.list_receipts(),
        *any_store.load_donors(),
        store.profile_to_dict(any_store.load_profile("n1")),
    ]
    for doc in loaded:
        assert "_id" not in doc and "seq" not in doc


def test_receipts_round_trip(any_store):
    for i in range(3):
        any_store.save_receipt({"receipt_id": f"r{i}", "amount": i, "timestamp": f"t{i}"})
    assert [r["receipt_id"] for r in any_store.list_receipts()] == ["r0", "r1", "r2"]


def test_profiles_round_trip_and_replace(any_store):
    assert any_store.load_profile("n1") is None
    p = Profile("n1", {"ein": ProfileField("83-4200562", "verified", "registry")})
    any_store.save_profile(p)
    p.documents.append({"filename": "a.txt", "sha256": "ab"})
    any_store.save_profile(p)
    assert any_store.load_profile("n1") == p


def test_payment_goes_through_the_store(any_store):
    from giving import gate
    from models import Ask

    nonprofit = any_store.load_nonprofits()[0]
    donor = any_store.load_donors()[0]
    ask = Ask("ask-s2", nonprofit["id"], "giver", "giver-x", 4000, "t", [], "")
    decision = gate.authorize(ask, donor, nonprofit, any_store.load_registry(), 0, 0)
    receipt = pay.pay(decision, nonprofit)
    assert [r["receipt_id"] for r in any_store.list_receipts()] == [receipt["receipt_id"]]
    assert [e["type"] for e in any_store.read_ledger()] == ["decision", "payment"]
    assert ledger.verify_chain()


def test_signups_are_listed_after_the_reference_data(any_store):
    nonprofit = {**json_file("nonprofits")[0], "id": "n99", "ein": "95-1831116"}
    donor = {**json_file("donors")[0], "id": "d99", "name": "Signed-up Giver"}
    any_store.add_nonprofit(nonprofit)
    any_store.add_donor(donor)
    assert any_store.load_nonprofits() == [*json_file("nonprofits"), nonprofit]
    assert any_store.load_donors() == [*json_file("donors"), donor]
    for doc in [*any_store.load_nonprofits(), *any_store.load_donors()]:
        assert "_id" not in doc
    assert any_store.load_registry() == json_file("registry")


def test_json_signups_never_touch_the_data_files(sandbox):
    before = {f.name: f.read_bytes() for f in DATA.glob("*.json")}
    JsonStore().add_donor({"id": "d99", "name": "Signed-up Giver", "policy": {}})
    assert {f.name: f.read_bytes() for f in DATA.glob("*.json")} == before
    assert (sandbox / "signups" / "donors.json").exists()


# --- MongoStore specifics (fake client) ------------------------------------------------------


def test_mongo_seq_is_unique_and_ordered():
    mongo = fake_mongo()
    for i in range(3):
        mongo.append_ledger({"n": i})
    assert [d["seq"] for d in mongo.db["ledger"].docs] == [1, 2, 3]
    with pytest.raises(DuplicateKeyError):
        mongo.db["ledger"].insert_one({"seq": 2})


def test_seed_leaves_runtime_collections_unless_reset():
    mongo = fake_mongo()
    mongo.append_ledger({"n": 1})
    seed_mongo.seed(mongo)
    assert len(mongo.read_ledger()) == 1
    assert mongo.load_registry() == json_file("registry")  # reloaded, not doubled
    seed_mongo.seed(mongo, reset=True)
    assert mongo.read_ledger() == []


def test_seed_keeps_signups_unless_reset():
    mongo = fake_mongo()
    mongo.add_donor({"id": "d99", "name": "Signed-up Giver", "policy": {}})
    seed_mongo.seed(mongo)
    assert [d["id"] for d in mongo.load_donors()][-1] == "d99"
    assert mongo.db["donors"].count_documents({}) == len(json_file("donors"))  # not copied in
    seed_mongo.seed(mongo, reset=True)
    assert mongo.load_donors() == json_file("donors")


# --- get_store and the fallback ---------------------------------------------------------------


def test_default_is_json(monkeypatch):
    monkeypatch.delenv("STORE", raising=False)
    assert isinstance(store.get_store(), JsonStore)


def test_bad_connection_falls_back_with_one_warning(monkeypatch, caplog):
    def unreachable(uri):
        raise TimeoutError("no server")

    monkeypatch.setenv("STORE", "mongo")
    monkeypatch.setenv("MONGODB_URI", "mongodb://user:secret@127.0.0.1:1")
    monkeypatch.setattr(store, "MongoStore", unreachable)
    with caplog.at_level(logging.WARNING, logger="giving.store"):
        first, second = store.get_store(), store.get_store()
    assert isinstance(first, JsonStore) and isinstance(second, JsonStore)
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "secret" not in warnings[0].getMessage()


def test_missing_uri_or_unseeded_database_falls_back(monkeypatch, caplog):
    monkeypatch.setenv("STORE", "mongo")
    monkeypatch.setenv("MONGODB_URI", "")
    assert isinstance(store.get_store(), JsonStore)

    monkeypatch.setenv("MONGODB_URI", "mongodb://empty")
    monkeypatch.setattr(store, "MongoStore", lambda uri: MongoStore(client=FakeClient()))
    with caplog.at_level(logging.WARNING, logger="giving.store"):
        assert isinstance(store.get_store(), JsonStore)
    assert "seed_mongo" in caplog.text


def test_reachable_seeded_mongo_is_used(monkeypatch):
    mongo = fake_mongo()
    monkeypatch.setenv("STORE", "mongo")
    monkeypatch.setenv("MONGODB_URI", "mongodb://fake")
    monkeypatch.setattr(store, "MongoStore", lambda uri: mongo)
    assert store.get_store() is mongo
    assert store.get_store() is mongo  # one connection, reused
