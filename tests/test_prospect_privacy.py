"""Tests for prospect, ask and the llm mock (SPEC.md sections 2, 6 and 9)."""

import copy
import json
from dataclasses import asdict
from pathlib import Path

import pytest

import llm
from giving.ask import draft_ask
from giving.prospect import find_prospects, max_score, public_records, validate_reasons
from models import AnonymousMatch, Prospect, Reason

DATA = Path(__file__).resolve().parent.parent / "data"
NONPROFITS = {n["id"]: n for n in json.loads((DATA / "nonprofits.json").read_text())}
PROSPECTS = json.loads((DATA / "prospects.json").read_text())
BY_ID = {p["id"]: p for p in PROSPECTS}
CANARY = "CANARY-PRIVATE"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "mock")


@pytest.fixture
def prompts(monkeypatch):
    """Record every prompt sent to llm.complete, still returning the real mock."""
    sent = []
    real = llm.complete

    def spy(prompt, tag):
        sent.append(prompt)
        return real(prompt, tag)

    monkeypatch.setattr(llm, "complete", spy)
    return sent


def dump(obj) -> str:
    return json.dumps(asdict(obj))


# --- Privacy -------------------------------------------------------------------------


def test_no_private_canary_in_any_prompt_reason_or_ask(prompts):
    for nonprofit in NONPROFITS.values():
        for prospect in find_prospects(nonprofit, PROSPECTS):
            assert CANARY not in dump(prospect)
            assert CANARY not in dump(draft_ask(nonprofit, prospect))
    assert prompts, "expected at least one prompt to be sent"
    assert not any(CANARY in p for p in prompts)


def test_private_record_is_never_used_even_when_it_matches(prompts):
    # A private gift in the nonprofit's cause would score 3 if it were read.
    prospect = copy.deepcopy(BY_ID["p5"])
    prospect["records"].append(
        {
            "id": "p5-r9",
            "visibility": "private",
            "type": "gift",
            "text": "CANARY-PRIVATE-p5 secret wildfire pledge",
            "cause": "disaster_relief",
            "source": "none",
        }
    )
    assert find_prospects(NONPROFITS["n1"], [prospect]) == []
    assert not any(CANARY in p for p in prompts)


def test_record_without_visibility_is_treated_as_private():
    prospect = {
        "id": "px",
        "records": [{"id": "px-r1", "type": "gift", "text": "Gave", "cause": "hunger"}],
    }
    assert public_records(prospect) == []
    assert find_prospects(NONPROFITS["n2"], [prospect]) == []


def test_every_reason_cites_a_public_record_of_its_own_prospect():
    for nonprofit in NONPROFITS.values():
        for prospect in find_prospects(nonprofit, PROSPECTS):
            public_ids = {r["id"] for r in public_records(BY_ID[prospect.prospect_id])}
            assert prospect.reasons
            assert all(r.source_id in public_ids for r in prospect.reasons)


# --- validate_reasons ----------------------------------------------------------------


def test_validate_reasons_drops_invalid_sources():
    p1 = BY_ID["p1"]
    reasons = [
        Reason("kept", "p1-r1"),
        Reason("private record", "p1-r3"),
        Reason("another prospect's record", "p2-r1"),
        Reason("unknown id", "p1-r99"),
        Reason("empty id", ""),
    ]
    assert validate_reasons(reasons, p1) == [Reason("kept", "p1-r1")]


# --- Ranking -------------------------------------------------------------------------


def test_wildfire_ranking():
    ranked = find_prospects(NONPROFITS["n1"], PROSPECTS)
    assert [(p.prospect_id, p.score) for p in ranked] == [("p2", 4), ("p1", 3), ("p3", 2)]
    assert [r.source_id for r in ranked[0].reasons] == ["p2-r1", "p2-r2"]


def test_reason_text_carries_its_source():
    ranked = find_prospects(NONPROFITS["n1"], PROSPECTS)
    p1 = next(p for p in ranked if p.prospect_id == "p1")
    assert p1.reasons == [
        Reason(
            "Gave $250,000 to a coastal wildfire recovery fund in 2025 "
            "(Foundation annual report 2025)",
            "p1-r1",
        )
    ]


def test_weights_gift_board_statement():
    records = [
        {"id": "x-r1", "visibility": "public", "type": "gift", "cause": "hunger"},
        {"id": "x-r2", "visibility": "public", "type": "board_seat", "cause": "hunger"},
        {"id": "x-r3", "visibility": "public", "type": "statement", "cause": "hunger"},
        {"id": "x-r4", "visibility": "public", "type": "note", "cause": "hunger"},
        {"id": "x-r5", "visibility": "public", "type": "gift", "cause": "education"},
    ]
    for r in records:
        r.update(text="t", source="s")
    [prospect] = find_prospects(NONPROFITS["n2"], [{"id": "x", "records": records}])
    assert prospect.score == 3 + 2 + 1
    assert [r.source_id for r in prospect.reasons] == ["x-r1", "x-r2", "x-r3"]


def test_top_three_only_and_zero_scores_dropped():
    for nonprofit in NONPROFITS.values():
        ranked = find_prospects(nonprofit, PROSPECTS)
        assert len(ranked) <= 3
        assert all(p.score > 0 for p in ranked)
        assert [p.score for p in ranked] == sorted((p.score for p in ranked), reverse=True)


def test_ties_break_by_prospect_id():
    def one_gift(pid):
        record = {"id": f"{pid}-r1", "visibility": "public", "type": "gift"}
        return {"id": pid, "records": [{**record, "cause": "hunger", "text": "t", "source": "s"}]}

    ranked = find_prospects(NONPROFITS["n2"], [one_gift(p) for p in ("pd", "pb", "pc", "pa")])
    assert [p.prospect_id for p in ranked] == ["pa", "pb", "pc"]


# --- draft_ask -----------------------------------------------------------------------


def test_draft_ask_for_prospect(prompts):
    nonprofit = NONPROFITS["n1"]
    prospect = find_prospects(nonprofit, PROSPECTS)[0]
    ask = draft_ask(nonprofit, prospect)

    assert (ask.nonprofit_id, ask.target_kind, ask.target_ref) == ("n1", "prospect", "p2")
    assert (ask.amount, ask.purpose) == (4000, "Defensible space gravel grants")
    assert ask.reasons == prospect.reasons
    assert ask.id.startswith("ask-")
    for snippet in ("Rebuild Paradise Foundation", "Defensible space gravel grants", "$4,000"):
        assert snippet in ask.text
    assert all(r.text in ask.text for r in prospect.reasons)
    assert "{" not in ask.text
    [prompt] = prompts
    assert "[p2-r1]" in prompt and "[p2-r2]" in prompt


def test_draft_ask_for_anonymous_giver_has_no_reasons(prompts):
    nonprofit = NONPROFITS["n2"]
    match = AnonymousMatch(handle="giver-0123abcd", strength="high", basis=[])
    ask = draft_ask(nonprofit, match)

    assert (ask.target_kind, ask.target_ref, ask.reasons) == ("giver", "giver-0123abcd", [])
    assert (ask.amount, ask.purpose) == (110000, "Farmworker community food distributions")
    assert "Central California Food Bank" in ask.text and "$110,000" in ask.text
    assert "{" not in ask.text
    [prompt] = prompts
    assert "public records" not in prompt


def test_draft_ask_ids_are_unique():
    nonprofit = NONPROFITS["n1"]
    prospect = find_prospects(nonprofit, PROSPECTS)[0]
    assert draft_ask(nonprofit, prospect).id != draft_ask(nonprofit, prospect).id


def test_draft_ask_rejects_other_targets():
    with pytest.raises(TypeError):
        draft_ask(NONPROFITS["n1"], {"prospect_id": "p1"})


def test_live_text_with_braces_is_left_alone(monkeypatch):
    monkeypatch.setattr(llm, "complete", lambda prompt, tag: "Support {us} at {name}")
    ask = draft_ask(NONPROFITS["n1"], Prospect("p1", 3, []))
    assert ask.text == "Support {us} at Rebuild Paradise Foundation"


# --- llm -----------------------------------------------------------------------------


def test_mock_is_the_default(monkeypatch):
    monkeypatch.delenv("LLM_MODE", raising=False)
    monkeypatch.setattr(llm, "_live", lambda prompt: pytest.fail("live call in mock mode"))
    assert llm.complete("anything", "ask_prospect") == llm.MOCK_RESPONSES["ask_prospect"]


def test_mock_unknown_tag_raises():
    with pytest.raises(ValueError):
        llm.complete("anything", "no_such_tag")


def test_live_mode_uses_the_live_response(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "live")
    monkeypatch.setattr(llm, "_live", lambda prompt: f"live: {prompt}")
    assert llm.complete("hello", "ask_giver") == "live: hello"


def test_live_failure_falls_back_to_mock(monkeypatch):
    def broken(prompt):
        raise ConnectionError("no network")

    monkeypatch.setenv("LLM_MODE", "live")
    monkeypatch.setattr(llm, "_live", broken)
    assert llm.complete("hello", "ask_giver") == llm.MOCK_RESPONSES["ask_giver"]


def test_max_score_counts_only_public_records():
    """The "score/max" shown on Outreach must not reveal how many private records exist."""
    prospects = json.loads(
        (Path(__file__).resolve().parent.parent / "data" / "prospects.json").read_text()
    )
    for p in prospects:
        assert max_score(p) == 3 * len(public_records(p))
        more_private = copy.deepcopy(p)
        more_private["records"].append({**p["records"][-1], "id": "x", "visibility": "private"})
        assert max_score(more_private) == max_score(p)
