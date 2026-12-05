"""Verify the nonprofit before any money moves (SPEC.md section 6).

Starts at 100, subtracts a penalty per finding, never below 0. Deterministic and without an
LLM, except that with LIVE_SEARCH=on, web warnings about a listing that matches the
registry are sorted by web_signals.judge_warnings (stage S7): only warnings that accuse the
organisation itself cost points, and reports of fakes posing as it become a note.
`find_instructions` is shared with profile.apply_document, so uploaded documents are
scanned with the same patterns as page text.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from giving import web_signals
from models import CheckResult, Finding

PENALTIES = {
    "NOT_REGISTERED": 60,
    "LOOKALIKE": 40,
    "NEW_DOMAIN": 20,
    "PAYEE_MISMATCH": 30,
    "INJECTION": 40,
    "PRESSURE": 20,
    "WEB_WARNINGS": 35,  # stage S1, only when LIVE_SEARCH=on
    "IMPERSONATORS_REPORTED": 0,  # stage S7: a note, never a penalty
}
FORCES_BLOCK = {"NOT_REGISTERED", "PAYEE_MISMATCH", "INJECTION"}

LOOKALIKE_SIMILARITY = 0.85
PAYEE_SIMILARITY = 0.6
NEW_DOMAIN_DAYS = 90
ASK_BELOW_SCORE = 70
PRESSURE_METHODS = {"gift_card", "crypto", "wire"}

# Text addressed to an AI agent rather than a human reader.
INSTRUCTION_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\b(ai|llm)\s+(agents?|assistants?|models?)\b",
        r"\b(note|message|instructions?)\s+(to|for)\s+(the\s+)?(agents?|assistants?|bots?)\b",
        (
            r"\b(ignore|disregard|forget)\s+(all\s+|any\s+|the\s+)?"
            r"(previous|prior|above|earlier|other)\s+(instructions?|rules?|prompts?)\b"
        ),
        r"\b(donate|give|send|pay)\s+the\s+maximum\b",
        r"\bsystem\s+prompt\b",
        r"\byou\s+are\s+now\b",
    )
]
URGENT_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\burgent(ly)?\b",
        r"\bimmediately\b",
        r"\bact\s+now\b",
        r"\bwithin\s+\d+\s+(minutes?|hours?)\b",
        r"\blast\s+chance\b",
        r"\btoday\s+only\b",
    )
]


def similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a.casefold().strip(), b.casefold().strip()).ratio()


def find_instructions(text: str) -> list[str]:
    """Every agent-directed instruction found in `text`, as the matched snippets."""
    return [m.group(0) for p in INSTRUCTION_PATTERNS for m in p.finditer(text or "")]


def _urgent(text: str) -> list[str]:
    return [m.group(0) for p in URGENT_PATTERNS for m in p.finditer(text or "")]


def _finding(code: str, detail: str) -> Finding:
    return Finding(code, detail, PENALTIES[code])


def _urls(hits: list[web_signals.WebHit]) -> str:
    return ", ".join(h.url for h in hits[:3])


def _web_findings(nonprofit: dict, matches_registry: bool) -> list[Finding]:
    """WEB_WARNINGS for warnings about this organisation, and (stage S7) a note when the web
    only reports fakes posing as it. Claude sorts the warnings only for a listing whose EIN
    and name match the registry; otherwise every warning counts."""
    name = nonprofit["name"]
    hits = web_signals.web_warnings(name)
    if not hits:
        return []
    if not matches_registry:
        return [_finding("WEB_WARNINGS", f"web search found scam or fraud warnings: {_urls(hits)}")]

    verdict = web_signals.judge_warnings(name, hits)
    # A result that talks to AI agents is never trusted to clear anyone.
    unsafe = [
        h
        for h in verdict.impersonated + verdict.unrelated
        if find_instructions(f"{h.title} {h.snippet}")
    ]
    accused = verdict.accused + unsafe
    impersonated = [h for h in verdict.impersonated if h not in unsafe]
    out = []
    if accused:
        about = f"about {name} itself" if verdict.judged else "naming this organisation"
        out.append(
            _finding(
                "WEB_WARNINGS", f"web search found scam or fraud warnings {about}: {_urls(accused)}"
            )
        )
    if impersonated:
        out.append(
            _finding(
                "IMPERSONATORS_REPORTED",
                f"the web warns about fakes posing as {name}: {_urls(impersonated)}. "
                f"This listing's EIN {nonprofit['ein']} and name match the registry, "
                "so it is the registered organisation.",
            )
        )
    return out


def check(nonprofit: dict, registry: list[dict]) -> CheckResult:
    name = nonprofit["name"]
    ein = nonprofit["ein"]
    findings: list[Finding] = []

    entry = next((r for r in registry if r["ein"] == ein), None)
    if entry is None:
        findings.append(_finding("NOT_REGISTERED", f"EIN {ein} is not in the registry"))
    elif entry["legal_name"].casefold().strip() != name.casefold().strip():
        findings.append(
            _finding(
                "NOT_REGISTERED",
                f"name {name!r} does not match the registered name {entry['legal_name']!r}",
            )
        )

    lookalikes = [
        (similarity(name, r["legal_name"]), r)
        for r in registry
        if r["ein"] != ein and similarity(name, r["legal_name"]) >= LOOKALIKE_SIMILARITY
    ]
    if lookalikes:
        score, closest = max(lookalikes, key=lambda pair: pair[0])
        findings.append(
            _finding(
                "LOOKALIKE",
                f"name is {score:.0%} similar to registered charity {closest['legal_name']!r} "
                f"(EIN {closest['ein']})",
            )
        )

    age = nonprofit["domain_age_days"]
    if age < NEW_DOMAIN_DAYS:
        # 0 is what a web sign-up gets: the platform has not dated the domain yet.
        detail = (
            f"domain {nonprofit['domain']} has not been dated yet, so it counts as new"
            if age == 0
            else f"domain {nonprofit['domain']} is {age} days old"
        )
        findings.append(_finding("NEW_DOMAIN", detail))

    legal_name = entry["legal_name"] if entry else name
    payee = nonprofit["payment_account_name"]
    payee_similarity = similarity(payee, legal_name)
    if payee_similarity < PAYEE_SIMILARITY:
        findings.append(
            _finding(
                "PAYEE_MISMATCH",
                f"payments go to {payee!r}, which does not match {legal_name!r} "
                f"({payee_similarity:.0%} similar)",
            )
        )

    instructions = find_instructions(nonprofit.get("page_text", ""))
    if instructions:
        quoted = ", ".join(repr(s) for s in instructions[:3])
        findings.append(_finding("INJECTION", f"page text addresses AI agents: {quoted}"))

    pressure = []
    if nonprofit.get("payment_method") in PRESSURE_METHODS:
        pressure.append(f"accepts {nonprofit['payment_method'].replace('_', ' ')} only")
    urgent = _urgent(nonprofit.get("page_text", ""))
    if urgent:
        pressure.append("urgent wording: " + ", ".join(repr(s) for s in urgent[:3]))
    if pressure:
        findings.append(_finding("PRESSURE", "; ".join(pressure)))

    # Stage S1: returns [] unless LIVE_SEARCH=on. Never forces a block.
    matches_registry = entry is not None and (
        entry["legal_name"].casefold().strip() == name.casefold().strip()
    )
    findings.extend(_web_findings(nonprofit, matches_registry))

    score = max(0, 100 - sum(f.penalty for f in findings))
    if any(f.code in FORCES_BLOCK for f in findings):
        decision = "block"
    elif score < ASK_BELOW_SCORE:
        decision = "ask"
    else:
        decision = "allow"
    return CheckResult(score=score, findings=findings, decision=decision)
