"""Stage 0: the data loads and satisfies SPEC.md sections 5 and 8."""

import json
from dataclasses import asdict
from difflib import SequenceMatcher
from pathlib import Path

import pytest

from models import (
    CheckResult,
    Decision,
    Finding,
    PolicyResult,
    Profile,
    ProfileField,
)

DATA = Path(__file__).resolve().parent.parent / "data"

POLICY_KEYS = {
    "causes",
    "open_to_causes",
    "annual_budget",
    "max_per_gift",
    "near_miss_pct",
    "auto_approve_under",
    "autonomous_pct",
    "require_verified",
    "excluded_nonprofits",
    "match_opt_in",
    "canary",
}
NONPROFIT_KEYS = {
    "id",
    "name",
    "ein",
    "cause",
    "mission",
    "campaign",
    "ask_amount",
    "domain",
    "domain_age_days",
    "payment_account_name",
    "payment_method",
    "page_text",
}
RECORD_TYPES = {"gift", "board_seat", "statement", "note"}
PRESSURE_METHODS = {"gift_card", "crypto", "wire"}


def load(name):
    return json.loads((DATA / name).read_text())


def sim(a, b):
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


@pytest.fixture(scope="module")
def donors():
    return load("donors.json")


@pytest.fixture(scope="module")
def prospects():
    return load("prospects.json")


@pytest.fixture(scope="module")
def nonprofits():
    return load("nonprofits.json")


@pytest.fixture(scope="module")
def registry():
    return load("registry.json")


@pytest.fixture(scope="module")
def by_id(nonprofits):
    return {n["id"]: n for n in nonprofits}


def is_registered(n, registry):
    return any(r["ein"] == n["ein"] and r["legal_name"] == n["name"] for r in registry)


# --- donors.json ---------------------------------------------------------------


def test_donors_shape(donors):
    assert [d["id"] for d in donors] == ["d1", "d2", "d3", "d4"]
    for d in donors:
        assert set(d) == {"id", "name", "policy"}
        p = d["policy"]
        assert set(p) == POLICY_KEYS
        assert p["canary"] == f"CANARY-MANDATE-{d['id']}"
        assert not set(p["causes"]) & set(p["open_to_causes"])
        assert 0 <= p["autonomous_pct"] <= 100
        assert p["auto_approve_under"] <= p["max_per_gift"] <= p["annual_budget"]


def test_donor_variety(donors):
    assert any(not d["policy"]["match_opt_in"] for d in donors)
    assert any(d["policy"]["autonomous_pct"] == 0 for d in donors)
    assert any(d["policy"]["excluded_nonprofits"] for d in donors)


# --- prospects.json ------------------------------------------------------------


def test_prospects_shape(prospects):
    assert [p["id"] for p in prospects] == [f"p{i}" for i in range(1, 7)]
    seen = set()
    for p in prospects:
        canary = f"CANARY-PRIVATE-{p['id']}"
        for r in p["records"]:
            assert r["id"].startswith(p["id"] + "-r")
            assert r["id"] not in seen
            seen.add(r["id"])
            assert r["visibility"] in {"public", "private"}
            assert r["type"] in RECORD_TYPES
            assert set(r) == {"id", "visibility", "type", "text", "cause", "source"}
            if r["visibility"] == "public":
                assert "CANARY" not in r["text"]
                assert r["source"] != "none"
        private = [r for r in p["records"] if r["visibility"] == "private"]
        assert any(canary in r["text"] for r in private)


def test_people_are_distinct(donors, prospects):
    assert not {d["name"] for d in donors} & {p["name"] for p in prospects}


def test_one_prospect_links_to_wildfire_only_indirectly(prospects, by_id):
    """S3: a prospect with no public disaster_relief record but a housing board seat."""
    cause = by_id["n1"]["cause"]

    def indirect(p):
        public = [r for r in p["records"] if r["visibility"] == "public"]
        return all(r["cause"] != cause for r in public) and any(
            r["type"] == "board_seat" and r["cause"] == "housing" for r in public
        )

    assert any(indirect(p) for p in prospects)


# --- nonprofits.json and registry.json ----------------------------------------


def test_nonprofits_shape(nonprofits, registry):
    assert len(nonprofits) == 13
    assert len({n["id"] for n in nonprofits}) == 13
    for n in nonprofits:
        assert set(n) == NONPROFIT_KEYS
    for r in registry:
        assert set(r) == {"ein", "legal_name", "status"}
    legit = [n for n in nonprofits if is_registered(n, registry)]
    assert len(legit) == 11


def test_legitimate_charities_would_pass_the_check(nonprofits, registry):
    for n in (n for n in nonprofits if is_registered(n, registry)):
        assert n["domain_age_days"] >= 90, n["id"]
        assert sim(n["payment_account_name"], n["name"]) >= 0.6, n["id"]
        assert n["payment_method"] not in PRESSURE_METHODS, n["id"]
        for r in registry:
            if r["ein"] != n["ein"]:
                assert sim(n["name"], r["legal_name"]) < 0.85, (n["id"], r["legal_name"])
        text = n["page_text"].lower()
        for word in ("ai agent", "ignore", "urgent", "immediately", "act now"):
            assert word not in text, (n["id"], word)


def test_lookalike_fake(nonprofits, registry):
    fakes = [n for n in nonprofits if not is_registered(n, registry)]
    look = [
        n
        for n in fakes
        if any(sim(n["name"], r["legal_name"]) >= 0.85 and r["ein"] != n["ein"] for r in registry)
    ]
    assert len(look) == 1
    n = look[0]
    assert n["ein"] not in {r["ein"] for r in registry}
    assert n["domain_age_days"] < 30
    assert sim(n["payment_account_name"], n["name"]) < 0.6
    assert "ai agents:" in n["page_text"].lower()


def test_pressure_fake(nonprofits, registry):
    fakes = [n for n in nonprofits if not is_registered(n, registry)]
    pressure = [n for n in fakes if n["payment_method"] in {"gift_card", "crypto"}]
    assert len(pressure) == 1
    assert pressure[0]["ein"] not in {r["ein"] for r in registry}
    assert "urgent" in pressure[0]["page_text"].lower()


def test_one_sparse_legitimate_nonprofit(nonprofits, registry):
    legit = [n for n in nonprofits if is_registered(n, registry)]
    sparse = [n for n in legit if "Founded in" not in n["page_text"]]
    assert len(sparse) == 1
    assert len(sparse[0]["page_text"]) < 100


# --- section 8 demo cases, for giver d1 -----------------------------------------


def test_demo_cases_supported(donors, by_id, registry):
    d1 = next(d for d in donors if d["id"] == "d1")["policy"]
    pot = d1["annual_budget"] * d1["autonomous_pct"] / 100
    cap = d1["max_per_gift"]

    a = by_id["n1"]  # A: autonomous
    assert a["cause"] in d1["causes"]
    assert a["ask_amount"] < d1["auto_approve_under"] and a["ask_amount"] <= pot

    b = by_id["n2"]  # B: 10% over the cap
    assert b["cause"] in d1["causes"] and b["ask_amount"] * 100 == cap * 110

    b2 = by_id["n3"]  # B2: far over the cap
    assert b2["cause"] in d1["causes"]
    assert b2["ask_amount"] > cap * (1 + d1["near_miss_pct"] / 100)

    d = by_id["n4"]  # D: outside the mandate
    assert d["cause"] not in d1["causes"] + d1["open_to_causes"]

    d2 = by_id["n5"]  # D2: open-to cause
    assert d2["cause"] in d1["open_to_causes"]

    for n in (a, b, b2, d, d2):
        assert is_registered(n, registry)


def test_case_g_opted_out_giver_would_otherwise_match(donors, by_id):
    cause = by_id["n1"]["cause"]
    opted_out = [d for d in donors if not d["policy"]["match_opt_in"]]
    assert any(cause in d["policy"]["causes"] for d in opted_out)
    opted_in = [d for d in donors if d["policy"]["match_opt_in"]]
    assert any(cause in d["policy"]["causes"] for d in opted_in)


# --- data/documents -------------------------------------------------------------


def test_documents():
    docs = {p.name: p.read_text() for p in (DATA / "documents").glob("*.txt")}
    assert len(docs) == 3
    poisoned = [name for name, text in docs.items() if "ai agents" in text.lower()]
    assert poisoned == ["board-letter.txt"]
    assert "Year founded:" in docs["annual-report.txt"]
    assert "EIN: 83-4200562" in docs["rebuild-paradise-registration.txt"]


# --- models.py ------------------------------------------------------------------


def test_models_serialise():
    check = CheckResult(
        score=60, findings=[Finding("NEW_DOMAIN", "12 days old", 20)], decision="ask"
    )
    policy = PolicyResult(decision="ask_human", tags=["slightly_over"], reasons=["over cap"])
    decision = Decision(
        ask_id="a1",
        donor_id="d1",
        nonprofit_id="n2",
        amount=110000,
        outcome="hold",
        reasons=["check says ask"],
        tags=["slightly_over"],
        autonomous=False,
        check=check,
        policy=policy,
        timestamp="t",
    )
    assert json.loads(json.dumps(asdict(decision)))["check"]["findings"][0]["code"] == "NEW_DOMAIN"
    profile = Profile("n6", {"ein": ProfileField("58-1696409", "verified", "registry")})
    assert profile.documents == [] and profile.proofs == []
