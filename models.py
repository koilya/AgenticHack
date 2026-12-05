"""Dataclasses shared by every module (SPEC.md section 5).

This file is a shared contract between the gate and outreach work. Do not change a
field, name or allowed value without agreeing it first and updating SPEC.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

# Allowed values, named so modules and tests can import them.
TargetKind = Literal["prospect", "giver"]
Strength = Literal["high", "medium"]
FieldStatus = Literal[
    "verified", "public", "document_backed", "self_declared", "conflict", "missing"
]
CheckDecision = Literal["allow", "ask", "block"]
PolicyDecision = Literal["accept", "ask_human", "decline"]
PolicyTag = Literal["autonomous", "needs_approval", "slightly_over", "new_interest"]
Outcome = Literal["allow", "hold", "block"]

# The only phrases an AnonymousMatch.basis may contain (SPEC.md section 6, matchmaker).
BASIS_PHRASES = (
    "gives to this cause",
    "open to this cause",
    "has given to similar organisations on the platform",
)


@dataclass
class Reason:
    text: str
    source_id: str  # id of one public record, e.g. "p1-r2"


@dataclass
class Prospect:
    prospect_id: str
    score: int
    reasons: list[Reason]


@dataclass
class AnonymousMatch:
    handle: str  # "giver-" + 8 hex chars, differs per nonprofit
    strength: Strength
    basis: list[str]  # only phrases from BASIS_PHRASES


@dataclass
class Ask:
    id: str
    nonprofit_id: str
    target_kind: TargetKind
    target_ref: str  # prospect_id for a prospect, handle for a giver
    amount: int
    purpose: str
    reasons: list[Reason]
    text: str


@dataclass
class ProfileField:
    value: str | None
    status: FieldStatus
    source: str


@dataclass
class Profile:
    nonprofit_id: str
    fields: dict[str, ProfileField]
    documents: list[dict] = field(default_factory=list)
    proofs: list[dict] = field(default_factory=list)


@dataclass
class Finding:
    code: str
    detail: str
    penalty: int


@dataclass
class CheckResult:
    score: int
    findings: list[Finding]
    decision: CheckDecision


@dataclass
class PolicyResult:
    decision: PolicyDecision
    tags: list[PolicyTag]
    reasons: list[str]


@dataclass
class Suggestion:
    nonprofit_id: str
    amount: int
    why: str


@dataclass
class Decision:
    ask_id: str
    donor_id: str
    nonprofit_id: str
    amount: int  # signed with the rest, so an allow pays only this amount to this charity
    outcome: Outcome
    reasons: list[str]
    tags: list[PolicyTag]
    autonomous: bool
    check: CheckResult
    policy: PolicyResult
    timestamp: str  # ISO 8601, UTC
    token: str = ""  # HMAC-SHA256 set by gate.authorize / gate.approve
