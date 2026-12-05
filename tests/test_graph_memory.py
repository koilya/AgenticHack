"""Tests for giving/graph_memory.py and the cognee ranker path (SPEC.md sections 2, 6, 9; S3).

cognee is replaced by a fake module with async functions: no network, no models.
"""

import asyncio
import json
import sys
import types
from pathlib import Path

import pytest

import llm
from giving import graph_memory, prospect
from giving.ask import draft_ask
from giving.graph_memory import GraphHit

DATA = Path(__file__).resolve().parent.parent / "data"
NONPROFITS = {n["id"]: n for n in json.loads((DATA / "nonprofits.json").read_text())}
PROSPECTS = json.loads((DATA / "prospects.json").read_text())
DONORS = json.loads((DATA / "donors.json").read_text())


class FakeCognee(types.SimpleNamespace):
    """Records calls; `results` is what search returns, `error` what it raises."""

    def __init__(self):
        super().__init__(
            added=[],
            cognified=[],
            searches=[],
            results=[],
            error=None,
            delay=0.0,
            SearchType=types.SimpleNamespace(CHUNKS="CHUNKS"),
        )

    async def add(self, data, dataset_name="main_dataset"):
        self.added.append((list(data), dataset_name))

    async def cognify(self, datasets=None):
        self.cognified.append(datasets)

    async def search(self, **kwargs):
        self.searches.append(kwargs)
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return self.results


@pytest.fixture
def cognee(monkeypatch):
    fake = FakeCognee()
    monkeypatch.setitem(sys.modules, "cognee", fake)
    monkeypatch.setenv("PROSPECT_ENGINE", "cognee")
    monkeypatch.setenv("LLM_MODE", "mock")
    return fake


def chunks(*texts, wrapped=True):
    items = [{"id": str(i), "text": t, "score": 0.1} for i, t in enumerate(texts)]
    if not wrapped:
        return items
    return [{"dataset_name": graph_memory.DATASET, "search_result": items}]


def text_for(record_id: str) -> str:
    pid = record_id.split("-")[0]
    p = next(p for p in PROSPECTS if p["id"] == pid)
    r = next(r for r in p["records"] if r["id"] == record_id)
    return graph_memory.record_text(p, r)


# --- build_graph ------------------------------------------------------------------------


def test_only_public_records_are_ingested(cognee):
    count = graph_memory.build_graph(PROSPECTS)
    [(texts, dataset)] = cognee.added
    public = [r for p in PROSPECTS for r in p["records"] if r["visibility"] == "public"]
    assert count == len(texts) == len(public)
    assert dataset == graph_memory.DATASET
    assert cognee.cognified == [[graph_memory.DATASET]]
    assert all(t.startswith(f"[{r['id']}] ") for t, r in zip(texts, public, strict=True))


def test_no_canary_of_either_kind_is_ingested(cognee):
    graph_memory.build_graph(PROSPECTS)
    blob = json.dumps(cognee.added)
    assert "CANARY-PRIVATE" not in blob and "CANARY-MANDATE" not in blob
    for donor in DONORS:  # givers and mandates are never ingested
        assert donor["name"] not in blob


def test_record_text_format():
    p1 = PROSPECTS[0]
    assert graph_memory.record_text(p1, p1["records"][1]) == (
        "[p1-r2] Adaeze Thornbury: Board member, regional food bank. Cause: hunger. "
        "Source: Organisation website."
    )


# --- find_related -----------------------------------------------------------------------


def test_search_uses_chunks_the_dataset_and_the_nonprofit_only(cognee):
    graph_memory.find_related(NONPROFITS["n1"])
    [call] = cognee.searches
    assert call["query_type"] == "CHUNKS"
    assert call["datasets"] == [graph_memory.DATASET]
    assert call["query_text"] == "disaster relief: Emergency housing after wildfires"


@pytest.mark.parametrize("wrapped", [True, False])
def test_ids_are_parsed_from_both_result_shapes(cognee, wrapped):
    cognee.results = chunks(text_for("p5-r1"), text_for("p1-r1"), wrapped=wrapped)
    hits = graph_memory.find_related(NONPROFITS["n1"])
    assert [(h.prospect_id, h.record_id) for h in hits] == [("p5", "p5-r1"), ("p1", "p1-r1")]


def test_hits_without_a_parsable_id_are_dropped(cognee):
    cognee.results = chunks("A wildfire donor with no id", "[p1] half an id", "[x1-r1] wrong")
    assert graph_memory.find_related(NONPROFITS["n1"]) == []


def test_duplicate_ids_are_reported_once(cognee):
    cognee.results = chunks(text_for("p1-r1"), text_for("p1-r1"))
    assert len(graph_memory.find_related(NONPROFITS["n1"])) == 1


def test_errors_return_nothing(cognee):
    cognee.error = RuntimeError("vector store down")
    assert graph_memory.find_related(NONPROFITS["n1"]) == []


def test_timeout_returns_nothing(cognee, monkeypatch):
    monkeypatch.setattr(graph_memory, "TIMEOUT_SECONDS", 0.01)
    cognee.delay = 1
    cognee.results = chunks(text_for("p1-r1"))
    assert graph_memory.find_related(NONPROFITS["n1"]) == []


def test_missing_cognee_returns_nothing(monkeypatch):
    monkeypatch.setitem(sys.modules, "cognee", None)
    assert graph_memory.find_related(NONPROFITS["n1"]) == []


# --- the ranker with PROSPECT_ENGINE=cognee ----------------------------------------------


def test_graph_finds_the_indirect_connection(cognee):
    # p5 sits on the board of a housing trust rebuilding homes lost to fire: not a
    # disaster_relief record, so the rules never find it for the wildfire fund.
    assert "p5" not in [p.prospect_id for p in prospect._from_rules(NONPROFITS["n1"], PROSPECTS)]
    cognee.results = chunks(text_for("p5-r1"), text_for("p2-r1"), text_for("p2-r2"))
    ranked = prospect.find_prospects(NONPROFITS["n1"], PROSPECTS)
    assert [(p.prospect_id, p.score) for p in ranked] == [("p2", 4), ("p5", 2)]
    [reason] = ranked[1].reasons
    assert reason.source_id == "p5-r1" and "(" in reason.text  # built from our data, with source


def test_a_hit_citing_another_prospects_record_is_rejected(cognee, monkeypatch):
    hits = [GraphHit("p1", "p2-r1", "[p2-r1] ..."), GraphHit("p1", "p1-r1", "[p1-r1] ...")]
    monkeypatch.setattr(graph_memory, "find_related", lambda nonprofit: hits)
    [p1] = prospect.find_prospects(NONPROFITS["n1"], PROSPECTS)
    assert [r.source_id for r in p1.reasons] == ["p1-r1"]


def test_a_hit_on_a_private_or_unknown_record_is_rejected(cognee):
    cognee.results = chunks("[p1-r3] leaked", "[p1-r99] invented", text_for("p3-r1"))
    ranked = prospect.find_prospects(NONPROFITS["n1"], PROSPECTS)
    assert [p.prospect_id for p in ranked] == ["p3"]


def test_empty_or_failed_graph_falls_back_to_rules(cognee):
    rules = prospect._from_rules(NONPROFITS["n1"], PROSPECTS)
    assert prospect.find_prospects(NONPROFITS["n1"], PROSPECTS) == rules  # no results
    cognee.error = RuntimeError("down")
    assert prospect.find_prospects(NONPROFITS["n1"], PROSPECTS) == rules


def test_privacy_holds_on_the_graph_path(cognee, monkeypatch):
    sent = []
    real = llm.complete
    monkeypatch.setattr(llm, "complete", lambda p, t: sent.append(p) or real(p, t))
    everything = [graph_memory.record_text(p, r) for p in PROSPECTS for r in p["records"]]
    cognee.results = chunks(*everything)  # even if private text came back, it must not leak
    for nonprofit in NONPROFITS.values():
        for p in prospect.find_prospects(nonprofit, PROSPECTS):
            assert "CANARY" not in json.dumps([r.__dict__ for r in p.reasons])
            assert "CANARY" not in draft_ask(nonprofit, p).text
    assert sent and not any("CANARY" in s for s in sent)


# --- relevance: distance cutoff and tie-break --------------------------------------------


def scored(*pairs):
    items = [{"text": text_for(rid), "score": d} for rid, d in pairs]
    return [{"dataset_name": graph_memory.DATASET, "search_result": items}]


def test_far_hits_are_dropped(cognee):
    cognee.results = scored(("p2-r1", 0.44), ("p5-r1", 0.50), ("p4-r3", 0.82), ("p6-r2", 0.98))
    hits = graph_memory.find_related(NONPROFITS["n1"])
    assert [h.record_id for h in hits] == ["p2-r1", "p5-r1"]


def test_hits_are_ordered_closest_first(cognee):
    cognee.results = scored(("p3-r1", 0.55), ("p5-r1", 0.50))
    assert [h.record_id for h in graph_memory.find_related(NONPROFITS["n1"])] == [
        "p5-r1",
        "p3-r1",
    ]


def test_graph_ties_go_to_the_closer_match(cognee):
    # The wildfire fund, as measured live: p3 and p5 both score 2 (board seats); p5's
    # record is closer, so p5 takes third place. The rules path still breaks ties by id.
    cognee.results = scored(
        ("p2-r2", 0.41), ("p2-r1", 0.44), ("p5-r1", 0.50), ("p1-r1", 0.51), ("p3-r1", 0.55)
    )
    ranked = prospect.find_prospects(NONPROFITS["n1"], PROSPECTS)
    assert [(p.prospect_id, p.score) for p in ranked] == [("p2", 4), ("p1", 3), ("p5", 2)]
