"""Tests for giving/store.py, stage S2 (SPEC.md sections 6 and 9).

JsonStore contract tests always run. MongoStore runs against a real cluster only when
MONGODB_URI is set, and against mongomock when that package is available.
"""

import json
import os
from pathlib import Path

import pytest

from giving import ledger, store

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture(autouse=True)
def json_default(monkeypatch, tmp_path):
    monkeypatch.setenv("STORE", "json")
    monkeypatch.setattr(ledger, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    store._mongo_cache.clear()


def _stores(tmp_path):
    yield store.JsonStore(tmp_path / "l.jsonl", tmp_path / "r", tmp_path / "p")
    if os.environ.get("MONGODB_URI"):
        s = store.MongoStore(os.environ["MONGODB_URI"])
        s.db = s.db.client["hang_test"]
        for c in ("ledger", "receipts", "profiles"):
            s.db[c].drop()
        yield s
    try:
        import mongomock
    except ImportError:
        return
    yield store.MongoStore("mongodb://mock", client=mongomock.MongoClient())


def each_store(test):
    def run(tmp_path):
        for s in _stores(tmp_path):
            test(s)

    run.__name__ = test.__name__
    return run


@each_store
def test_loads_match_json(s):
    for name in store.REFERENCE:
        assert getattr(s, f"load_{name}")() == json.loads((DATA / f"{name}.json").read_text())


@each_store
def test_ledger_order_and_no_id_leak(s):
    for n in range(5):
        s.append_ledger({"type": "decision", "n": n})
    rows = s.read_ledger()
    assert [r["n"] for r in rows] == list(range(5))
    assert all("_id" not in r and "seq" not in r for r in rows)


@each_store
def test_receipts_and_profiles_round_trip(s):
    s.save_receipt({"receipt_id": "rcpt-1", "amount": 5, "timestamp": "t1"})
    assert s.list_receipts() == [{"receipt_id": "rcpt-1", "amount": 5, "timestamp": "t1"}]
    assert s.load_profile("n1") is None
    s.save_profile({"nonprofit_id": "n1", "fields": {"ein": "x"}})
    s.save_profile({"nonprofit_id": "n1", "fields": {"ein": "y"}})
    assert s.load_profile("n1") == {"nonprofit_id": "n1", "fields": {"ein": "y"}}


def test_chain_survives_round_trip_through_mongo(monkeypatch):
    mongomock = pytest.importorskip("mongomock")
    mock = store.MongoStore("mongodb://mock", client=mongomock.MongoClient())
    monkeypatch.setattr(store, "get_store", lambda **_: mock)
    for n in range(4):
        ledger.append({"type": "decision", "n": n})
    assert ledger.verify_chain()
    mock.db.ledger.update_one({"seq": 2}, {"$set": {"n": 99}})
    assert not ledger.verify_chain()


def test_default_is_json(tmp_path):
    assert isinstance(store.get_store(), store.JsonStore)


def test_mongo_without_uri_falls_back(monkeypatch):
    monkeypatch.setenv("STORE", "mongo")
    monkeypatch.setenv("MONGODB_URI", "")
    assert isinstance(store.get_store(), store.JsonStore)


def test_bad_connection_falls_back(monkeypatch):
    monkeypatch.setenv("STORE", "mongo")
    monkeypatch.setenv("MONGODB_URI", "mongodb://unreachable.invalid")

    def boom(self, uri, client=None):
        raise ConnectionError("no route")

    monkeypatch.setattr(store.MongoStore, "__init__", boom)
    assert isinstance(store.get_store(), store.JsonStore)
    assert store.get_store() is not None  # failure is cached, no second timeout
