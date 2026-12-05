"""Tests for giving/profile.py (SPEC.md sections 6, 8 and 9)."""

import json
from pathlib import Path

import pytest

from giving import charity_check, profile
from models import Profile

DATA = Path(__file__).resolve().parent.parent / "data"
NONPROFITS = {n["id"]: n for n in json.loads((DATA / "nonprofits.json").read_text())}
REGISTRY = json.loads((DATA / "registry.json").read_text())


def prefill(nid: str) -> Profile:
    return profile.prefill(NONPROFITS[nid], REGISTRY)


def statuses(p: Profile) -> dict[str, str]:
    return {name: f.status for name, f in p.fields.items()}


# --- prefill (N1) --------------------------------------------------------------------


def test_prefill_has_every_field():
    assert tuple(prefill("n1").fields) == profile.FIELDS


def test_prefill_marks_registry_matches_verified():
    p = prefill("n1")
    for name, value in [
        ("legal_name", "Coastal Wildfire Relief Fund"),
        ("ein", "00-0000001"),
        ("registration_status", "active"),
    ]:
        assert (p.fields[name].value, p.fields[name].status) == (value, "verified")
        assert p.fields[name].source == profile.REGISTRY_SOURCE


def test_prefill_reads_public_data():
    p = prefill("n1")
    expected = {
        "cause": "disaster_relief",
        "mission": "Emergency housing after wildfires",
        "website": "coastalwildfirerelief.example",
        "payment_account_name": "Coastal Wildfire Relief Fund",
        "programs": "emergency shelter, temporary rental support, rebuild grants",
        "location": "Ventura, California",
        "year_founded": "2011",
        "contact": "hello@coastalwildfirerelief.example",
    }
    for name, value in expected.items():
        assert (p.fields[name].value, p.fields[name].status) == (value, "public"), name


def test_sparse_nonprofit_has_missing_fields():
    p = prefill("n6")
    for name in ("programs", "location", "year_founded", "contact"):
        assert (p.fields[name].value, p.fields[name].status) == (None, "missing")
    assert p.fields["legal_name"].status == "verified"


def test_fake_is_never_verified():
    p = prefill("n7")  # look-alike: EIN not in the registry
    assert "verified" not in statuses(p).values()
    assert (p.fields["legal_name"].value, p.fields["legal_name"].status) == (
        "Coastal Wildfire Releif Fund",
        "public",
    )
    assert p.fields["registration_status"].status == "missing"


def test_name_mismatch_with_registry_is_not_verified():
    nonprofit = {**NONPROFITS["n1"], "name": "Coastal Wildfire Relief Fnd"}
    p = profile.prefill(nonprofit, REGISTRY)
    assert p.fields["legal_name"].status == "public"
    assert p.fields["ein"].status == "verified"


# --- set_field -----------------------------------------------------------------------


def test_set_field_is_self_declared():
    p = profile.set_field(prefill("n6"), "location", "Asheville, North Carolina ")
    assert (p.fields["location"].value, p.fields["location"].status) == (
        "Asheville, North Carolina",
        "self_declared",
    )


def test_set_field_does_not_mutate_the_original():
    original = prefill("n6")
    profile.set_field(original, "location", "Asheville")
    assert original.fields["location"].status == "missing"


def test_set_field_cannot_touch_a_verified_field():
    with pytest.raises(PermissionError):
        profile.set_field(prefill("n1"), "ein", "99-9999999")


def test_set_field_rejects_unknown_fields():
    with pytest.raises(ValueError):
        profile.set_field(prefill("n1"), "bank_pin", "1234")


# --- to_agent_json -------------------------------------------------------------------


def test_to_agent_json_shape():
    p = prefill("n1")
    p.documents.append({"filename": "a.txt", "sha256": "ab" * 32, "text": "not exported"})
    p.proofs.append({"filename": "photo.jpg", "description": "shelter", "sha256": "cd" * 32})
    out = profile.to_agent_json(p, charity_check.check(NONPROFITS["n1"], REGISTRY))

    assert out["nonprofit_id"] == "n1"
    assert out["fields"]["ein"] == {
        "value": "00-0000001",
        "status": "verified",
        "source": "charity registry",
    }
    assert out["documents"] == [{"filename": "a.txt", "sha256": "ab" * 32}]
    assert out["proofs"][0]["note"] == profile.PROOF_NOTE
    assert out["charity_check"] == {"decision": "allow", "score": 100, "findings": []}
    json.dumps(out)  # serialisable


def test_to_agent_json_carries_findings_for_a_fake():
    out = profile.to_agent_json(prefill("n7"), charity_check.check(NONPROFITS["n7"], REGISTRY))
    assert out["charity_check"]["decision"] == "block"
    assert {"NOT_REGISTERED", "INJECTION"} <= {f["code"] for f in out["charity_check"]["findings"]}
