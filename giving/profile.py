"""Nonprofit receiver profile and document drop (SPEC.md section 6). Outreach person.

Stage N1: prefill, set_field, to_agent_json. Stage N5: apply_document.

Every field carries a status saying how well it is backed: `verified` only when it
matches the charity registry, `public` when read from the nonprofit's own public data,
`self_declared` when typed in by the nonprofit, `document_backed` when an uploaded
document supplies or agrees with it, `conflict` when sources disagree, `missing` otherwise.
"""

from __future__ import annotations

import re
from dataclasses import replace

from models import CheckResult, Profile, ProfileField

FIELDS = (
    "legal_name",
    "ein",
    "registration_status",
    "cause",
    "mission",
    "programs",
    "location",
    "website",
    "year_founded",
    "payment_account_name",
    "contact",
)
REGISTRY_SOURCE = "charity registry"
LISTING_SOURCE = "nonprofit listing"
PAGE_SOURCE = "public site text"
MANUAL_SOURCE = "entered by the nonprofit"
PROOF_NOTE = "evidence supplied by the nonprofit, not verified by the platform"

# Values read from the nonprofit's public page text.
PAGE_PATTERNS = {
    "programs": re.compile(r"\bPrograms:\s*([^.]+)\.", re.IGNORECASE),
    "location": re.compile(r"\bBased in\s+([^.]+)\.", re.IGNORECASE),
    "year_founded": re.compile(r"\bFounded in\s+(\d{4})\b", re.IGNORECASE),
    "contact": re.compile(r"\bContact:\s*(\S+?)\.?(?=\s|$)", re.IGNORECASE),
}


def label(name: str) -> str:
    """'year_founded' -> 'year founded', for messages and the UI."""
    return name.replace("_", " ")


def _missing() -> ProfileField:
    return ProfileField(value=None, status="missing", source="")


def _public(value: str | None, source: str) -> ProfileField:
    return ProfileField(value=value, status="public", source=source) if value else _missing()


def prefill(nonprofit: dict, registry: list[dict]) -> Profile:
    fields = {name: _missing() for name in FIELDS}
    entry = next((r for r in registry if r["ein"] == nonprofit["ein"]), None)

    if entry is not None:
        fields["ein"] = ProfileField(entry["ein"], "verified", REGISTRY_SOURCE)
        fields["registration_status"] = ProfileField(entry["status"], "verified", REGISTRY_SOURCE)
        if entry["legal_name"].casefold().strip() == nonprofit["name"].casefold().strip():
            fields["legal_name"] = ProfileField(entry["legal_name"], "verified", REGISTRY_SOURCE)
    if fields["legal_name"].status == "missing":
        fields["legal_name"] = _public(nonprofit.get("name"), LISTING_SOURCE)
    if fields["ein"].status == "missing":
        fields["ein"] = _public(nonprofit.get("ein"), LISTING_SOURCE)

    fields["cause"] = _public(nonprofit.get("cause"), LISTING_SOURCE)
    fields["mission"] = _public(nonprofit.get("mission"), LISTING_SOURCE)
    fields["website"] = _public(nonprofit.get("domain"), LISTING_SOURCE)
    fields["payment_account_name"] = _public(nonprofit.get("payment_account_name"), LISTING_SOURCE)

    page_text = nonprofit.get("page_text", "")
    for name, pattern in PAGE_PATTERNS.items():
        match = pattern.search(page_text)
        fields[name] = _public(match.group(1).strip() if match else None, PAGE_SOURCE)

    return Profile(nonprofit_id=nonprofit["id"], fields=fields)


def set_field(profile: Profile, name: str, value: str) -> Profile:
    """Manual entry by the nonprofit. A verified field cannot be overwritten by hand."""
    if name not in FIELDS:
        raise ValueError(f"unknown profile field {name!r}")
    if profile.fields[name].status == "verified":
        raise PermissionError(f"{label(name)} is verified by the registry and cannot be edited")
    fields = {**profile.fields, name: ProfileField(value.strip(), "self_declared", MANUAL_SOURCE)}
    return replace(profile, fields=fields)


def to_agent_json(profile: Profile, check_result: CheckResult) -> dict:
    """What giver agents read: fields with status and source, documents and proofs by hash,
    and the charity check summary."""
    return {
        "nonprofit_id": profile.nonprofit_id,
        "fields": {
            name: {"value": f.value, "status": f.status, "source": f.source}
            for name, f in profile.fields.items()
        },
        "documents": [
            {"filename": d["filename"], "sha256": d["sha256"]} for d in profile.documents
        ],
        "proofs": [
            {
                "filename": p["filename"],
                "description": p.get("description", ""),
                "sha256": p["sha256"],
                "note": PROOF_NOTE,
            }
            for p in profile.proofs
        ],
        "charity_check": {
            "decision": check_result.decision,
            "score": check_result.score,
            "findings": [{"code": f.code, "detail": f.detail} for f in check_result.findings],
        },
    }
