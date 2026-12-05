"""Tests for giving/graph_memory.py, stage S3 (SPEC.md sections 6 and 9). cognee mocked."""

import json
from pathlib import Path

import pytest

from giving import graph_memory, prospect
from models import Reason

DATA = Path(__file__).resolve().parent.parent / "data"
PROSPECTS = json.loads((DATA / "prospects.json").read_text())
DONORS = json.loads((DATA / "donors.json").read_text())
NONPROFITS = {n["id"]: n for n in json.loads((DATA / "nonprofits.json").read_text())}


def test_only_public_records_ingested(monkeypatch):
    sent = []
    monkeypatch.setattr(graph_memory, "_run", lambda factory, timeout=None: None)
    monkeypatch.setattr(graph_memory, "_add_and_cognify", lambda texts: sent.extend(texts))
    n = graph_memory.build_graph(PROSPECTS)
    public = [r for p in PROSPECTS for r in p["records"] if r["visibility"] == "public"]
    assert n == len(sent) == len(public)
    blob = "\n".join(sent)
    assert "CANARY-PRIVATE" not in blob and "CANARY-MANDATE" not in blob
    assert all(t.startswith("[p") for t in sent)
    for d in DONORS:  # givers are never ingested
        assert d["name"] not in blob


def test_hits_without_id_dropped(monkeypatch):
    monkeypatch.setattr(
        graph_memory, "_search", lambda q: ["no id here", "[p1-r1] wildfire gift", "[p2-r9] x"]
    )
    hits = graph_memory.find_related(NONPROFITS["n1"])
    assert [h.record_id for h in hits] == ["p1-r1", "p2-r9"]


def test_error_falls_back_to_rules(monkeypatch):
    monkeypatch.setenv("PROSPECT_ENGINE", "cognee")

    def boom(q):
        raise RuntimeError("cognee down")

    monkeypatch.setattr(graph_memory, "_search", boom)
    assert graph_memory.find_related(NONPROFITS["n1"]) == []
    rules = prospect._rank(NONPROFITS["n1"], PROSPECTS)
    assert prospect.find_prospects(NONPROFITS["n1"], PROSPECTS) == rules


def test_cognee_candidates_still_scored_and_validated(monkeypatch):
    monkeypatch.setenv("PROSPECT_ENGINE", "cognee")
    monkeypatch.setattr(graph_memory, "_search", lambda q: ["[p1-r1] gift"])
    ranked = prospect.find_prospects(NONPROFITS["n1"], PROSPECTS)
    assert [p.prospect_id for p in ranked] == ["p1"]
    for p in ranked:
        own = next(x for x in PROSPECTS if x["id"] == p.prospect_id)
        assert prospect.validate_reasons(p.reasons, own) == p.reasons


def test_reason_citing_another_prospects_record_is_rejected():
    p1 = next(x for x in PROSPECTS if x["id"] == "p1")
    other = next(r for x in PROSPECTS if x["id"] != "p1" for r in x["records"])
    assert prospect.validate_reasons([Reason("borrowed", other["id"])], p1) == []


@pytest.mark.parametrize("engine", ["rules", "cognee"])
def test_no_private_canary_in_output(monkeypatch, engine):
    monkeypatch.setenv("PROSPECT_ENGINE", engine)
    monkeypatch.setattr(graph_memory, "_search", lambda q: ["[p1-r3] CANARY-PRIVATE-p1"])
    for n in NONPROFITS.values():
        for p in prospect.find_prospects(n, PROSPECTS):
            assert all("CANARY" not in r.text for r in p.reasons)
