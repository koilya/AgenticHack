"""Tests for giving/policy.py (SPEC.md sections 6 and 9)."""

import json
from pathlib import Path

import pytest

from giving.policy import screen_ask
from models import Ask

DATA = Path(__file__).resolve().parent.parent / "data"
NONPROFITS = {n["id"]: n for n in json.loads((DATA / "nonprofits.json").read_text())}
DONORS = {d["id"]: d for d in json.loads((DATA / "donors.json").read_text())}
D1 = DONORS["d1"]["policy"]  # budget 500k, cap 100k, near miss 20%, auto under 5k, pot 50k


def screen(nid, amount, policy=D1, spent=0, autonomous_spent=0):
    ask = Ask(f"ask-{nid}", nid, "giver", "giver-test", amount, "test", [], "")
    return screen_ask(ask, NONPROFITS[nid], policy, spent, autonomous_spent)


def test_case_a_autonomous():
    result = screen("n1", 4000)
    assert (result.decision, result.tags) == ("accept", ["autonomous"])


def test_case_b_slightly_over():
    result = screen("n2", 110000)
    assert (result.decision, result.tags) == ("ask_human", ["slightly_over"])


def test_near_miss_upper_edge():
    assert screen("n2", 120000).tags == ["slightly_over"]
    assert screen("n2", 120001).decision == "decline"


def test_case_b2_far_over_declines():
    assert screen("n3", 150000).decision == "decline"
    assert screen("n2", 150000).decision == "decline"


def test_case_d_cause_outside_mandate_declines():
    assert screen("n4", 4000).decision == "decline"


def test_case_d2_open_to_cause_is_new_interest():
    result = screen("n5", 6000)
    assert (result.decision, result.tags) == ("ask_human", ["new_interest"])
    # Small enough to be autonomous, but a new interest always goes to the human.
    assert screen("n5", 1000).tags == ["new_interest"]


def test_new_interest_and_slightly_over_together():
    result = screen("n5", 110000)
    assert result.decision == "ask_human"
    assert set(result.tags) == {"new_interest", "slightly_over"}


def test_case_f_pot_used_up_needs_approval():
    result = screen("n1", 4000, autonomous_spent=48000)
    assert (result.decision, result.tags) == ("ask_human", ["needs_approval"])


def test_pot_upper_edge_is_still_autonomous():
    assert screen("n1", 4000, autonomous_spent=46000).tags == ["autonomous"]


def test_at_auto_approve_ceiling_needs_approval():
    assert screen("n1", 5000).tags == ["needs_approval"]
    assert screen("n2", 50000).tags == ["needs_approval"]


def test_excluded_nonprofit_declines():
    assert screen("n3", 1000, policy=DONORS["d2"]["policy"]).decision == "decline"
    assert screen("n1", 4000, policy={**D1, "excluded_nonprofits": ["n1"]}).decision == "decline"


def test_budget_exhausted_declines():
    assert screen("n1", 4000, spent=497000).decision == "decline"
    assert screen("n1", 4000, spent=496000).decision == "accept"  # exactly at budget is fine


@pytest.mark.parametrize("nid", sorted(NONPROFITS))
@pytest.mark.parametrize("amount", [1, 500, 2499, 10000, 25000])
def test_autonomous_pct_zero_never_autonomous(nid, amount):
    policy = DONORS["d2"]["policy"]
    assert policy["autonomous_pct"] == 0
    assert "autonomous" not in screen(nid, amount, policy=policy).tags


def test_every_result_has_a_reason():
    for nid, amount in [("n1", 4000), ("n2", 110000), ("n3", 150000), ("n4", 4000)]:
        assert screen(nid, amount).reasons
