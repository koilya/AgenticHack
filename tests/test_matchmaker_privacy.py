"""Tests for giving/matchmaker.py and its privacy rules (SPEC.md sections 2, 6, 8 and 9)."""

import copy
import json
import re
from dataclasses import asdict
from pathlib import Path

import pytest

import llm
from giving import ledger, matchmaker, pay
from giving.ask import draft_ask
from models import BASIS_PHRASES, AnonymousMatch

DATA = Path(__file__).resolve().parent.parent / "data"
NONPROFITS = {n["id"]: n for n in json.loads((DATA / "nonprofits.json").read_text())}
DONORS = json.loads((DATA / "donors.json").read_text())
BY_ID = {d["id"]: d for d in DONORS}


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("GATE_SECRET", "test-secret")
    monkeypatch.setenv("LLM_MODE", "mock")
    monkeypatch.setattr(ledger, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    monkeypatch.setattr(pay, "RECEIPTS_DIR", tmp_path / "receipts")
    return tmp_path


@pytest.fixture
def prompts(monkeypatch):
    sent = []
    real = llm.complete

    def spy(prompt, tag):
        sent.append(prompt)
        return real(prompt, tag)

    monkeypatch.setattr(llm, "complete", spy)
    return sent


def leaks(text: str) -> list[str]:
    """Every giver name, giver id or mandate canary found in `text`."""
    found = [d["name"] for d in DONORS if d["name"] in text]
    found += re.findall(r"\bd\d+\b", text)
    found += re.findall(r"CANARY-MANDATE[-\w]*", text)
    return found


def payment(donor_id: str, cause: str) -> dict:
    return {"type": "payment", "donor_id": donor_id, "cause": cause, "amount": 1000}


def handles(matches) -> list[str]:
    return [m.handle for m in matches]


# --- who appears -----------------------------------------------------------------------


def test_opted_out_giver_never_appears():
    d3 = BY_ID["d3"]  # disaster_relief + housing, match_opt_in false
    history = [payment("d3", c) for c in ("disaster_relief", "housing") for _ in range(3)]
    for nonprofit in NONPROFITS.values():
        matches = matchmaker.interested_givers(nonprofit, DONORS, history)
        assert matchmaker.handle_for(d3["id"], nonprofit["id"]) not in handles(matches)


def test_wildfire_fund_sees_only_the_matching_opted_in_giver():
    [match] = matchmaker.interested_givers(NONPROFITS["n1"], DONORS, [])
    assert match.handle == matchmaker.handle_for("d1", "n1")
    assert (match.strength, match.basis) == ("medium", ["gives to this cause"])


def test_prior_payments_raise_strength_and_are_capped():
    nonprofit = NONPROFITS["n1"]
    once = matchmaker.interested_givers(nonprofit, DONORS, [payment("d1", "disaster_relief")])
    assert once[0].strength == "high"
    assert once[0].basis == [
        "gives to this cause",
        "has given to similar organisations on the platform",
    ]

    # d2 is only open to disaster relief (1 point): one prior payment lifts it to 3.
    d2_handle = matchmaker.handle_for("d2", "n1")
    assert d2_handle not in handles(matchmaker.interested_givers(nonprofit, DONORS, []))
    lifted = matchmaker.interested_givers(nonprofit, DONORS, [payment("d2", "disaster_relief")])
    [d2] = [m for m in lifted if m.handle == d2_handle]
    assert (d2.strength, d2.basis) == ("medium", ["open to this cause", BASIS_PHRASES[2]])

    # Payments count 2 each, capped at 4: 1 + 4 = 5 however many there are.
    many = [payment("d2", "disaster_relief")] * 5
    [d2] = [
        m for m in matchmaker.interested_givers(nonprofit, DONORS, many) if m.handle == d2_handle
    ]
    assert d2.strength == "high"


def test_payments_to_another_cause_do_not_count():
    history = [payment("d2", "hunger")] * 3
    matches = matchmaker.interested_givers(NONPROFITS["n1"], DONORS, history)
    assert matchmaker.handle_for("d2", "n1") not in handles(matches)


def test_results_sorted_strongest_first():
    history = [payment("d2", "hunger")]
    matches = matchmaker.interested_givers(NONPROFITS["n2"], DONORS, history)
    assert handles(matches)[0] == matchmaker.handle_for("d2", "n2")
    assert [m.strength for m in matches] == ["high", "medium"]


def test_basis_uses_only_fixed_phrases():
    history = [payment(d["id"], n["cause"]) for d in DONORS for n in NONPROFITS.values()]
    for nonprofit in NONPROFITS.values():
        for match in matchmaker.interested_givers(nonprofit, DONORS, history):
            assert set(match.basis) <= set(BASIS_PHRASES)
            assert re.fullmatch(r"giver-[0-9a-f]{8}", match.handle)


def test_same_giver_gets_different_handles_for_two_nonprofits():
    [for_n1] = matchmaker.interested_givers(NONPROFITS["n1"], DONORS, [])
    for_n2 = matchmaker.interested_givers(NONPROFITS["n2"], DONORS, [])
    assert matchmaker.handle_for("d1", "n2") in handles(for_n2)
    assert for_n1.handle != matchmaker.handle_for("d1", "n2")


# --- nothing private reaches the nonprofit side ----------------------------------------


def test_output_and_asks_carry_no_giver_name_id_or_mandate(prompts):
    history = [payment(d["id"], n["cause"]) for d in DONORS for n in NONPROFITS.values()]
    for nonprofit in NONPROFITS.values():
        matches = matchmaker.interested_givers(nonprofit, DONORS, history)
        assert not leaks(json.dumps([asdict(m) for m in matches]))
        for match in matches:
            assert not leaks(json.dumps(asdict(draft_ask(nonprofit, match))))
    assert prompts
    for prompt in prompts:
        assert not leaks(prompt)


# --- route_ask -------------------------------------------------------------------------


def send(nid: str, donor_id: str = "d1", donors=None) -> AnonymousMatch:
    nonprofit = NONPROFITS[nid]
    handle = matchmaker.handle_for(donor_id, nid)
    match = AnonymousMatch(handle=handle, strength="medium", basis=[])
    matchmaker.route_ask(handle, nonprofit, draft_ask(nonprofit, match), donors=donors)
    return match


def test_route_ask_reaches_the_right_inbox():
    match = send("n2", "d2")  # d2: hunger is a mandate cause, $110,000 is way over its cap
    route, decision = ledger.entries()
    assert route["type"] == "match_route" and route["handle"] == match.handle
    assert "donor_id" not in route and not leaks(json.dumps(route))
    assert decision["type"] == "decision" and decision["donor_id"] == "d2"
    assert decision["ask_id"] == route["ask_id"]


def test_routed_case_a_is_paid_by_the_agent():
    send("n1")
    [paid] = [e for e in ledger.entries() if e["type"] == "payment"]
    assert (paid["donor_id"], paid["amount"], paid["autonomous"]) == ("d1", 4000, True)


def test_routed_case_c_is_blocked():
    send("n7")
    [decision] = [e for e in ledger.entries() if e["type"] == "decision"]
    assert decision["outcome"] == "block" and decision["check"]["decision"] == "block"
    assert not [e for e in ledger.entries() if e["type"] == "payment"]


def test_route_ask_uses_the_mandate_passed_in():
    donors = copy.deepcopy(DONORS)
    donors[0]["policy"]["autonomous_pct"] = 0  # d1 edited on screen: no autonomous gifts
    send("n1", donors=donors)
    [decision] = [e for e in ledger.entries() if e["type"] == "decision"]
    assert decision["outcome"] == "hold" and decision["tags"] == ["needs_approval"]


def test_route_ask_refuses_unknown_or_opted_out_handles():
    nonprofit = NONPROFITS["n1"]
    for handle in ("giver-00000000", matchmaker.handle_for("d3", "n1")):
        match = AnonymousMatch(handle=handle, strength="medium", basis=[])
        with pytest.raises(LookupError):
            matchmaker.route_ask(handle, nonprofit, draft_ask(nonprofit, match))
    assert ledger.entries() == []


def test_route_ask_refuses_a_handle_from_another_nonprofit():
    handle = matchmaker.handle_for("d1", "n2")
    match = AnonymousMatch(handle=handle, strength="medium", basis=[])
    with pytest.raises(LookupError):
        matchmaker.route_ask(handle, NONPROFITS["n1"], draft_ask(NONPROFITS["n1"], match))


def test_route_ask_refuses_a_mismatched_ask():
    handle = matchmaker.handle_for("d1", "n1")
    other = AnonymousMatch(handle=matchmaker.handle_for("d1", "n2"), strength="medium", basis=[])
    with pytest.raises(ValueError):
        matchmaker.route_ask(handle, NONPROFITS["n1"], draft_ask(NONPROFITS["n1"], other))
