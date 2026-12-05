"""HTTP API for the web UI in web/ (SPEC.md section 7). Stage U1.

Every route calls the same giving/* functions the Streamlit app calls; no business rule
lives here. Routes are grouped by who sees them:

- /api/nonprofit/{id}/...  nonprofit-facing. Never returns a giver's name, id or any
  mandate field (SPEC.md section 2): interested givers appear only as anonymous matches.
- /api/giver/{id}/...      the giver's own mandate, inbox, suggestions and agent.
- /api/attack              the before/after demo with the naive agent.
- /api/ledger              the audit view. The only place giver ids are shown.
- POST /api/nonprofits, POST /api/givers, GET /api/registry/{ein}: sign-up. A new
  nonprofit is checked like any other: verified only if its EIN and name match the
  registry. Sign-ups are saved through the store (out/signups/ with STORE=json).

Mandate edits, the protection switch, chat history and demo results live in memory for
as long as the server runs, like a Streamlit session did. data/*.json is never
written. When web/dist exists (after `npm --prefix web run build`), the built frontend
is served at /.

Run with: uv run --env-file .env uvicorn server:app
"""

from __future__ import annotations

import base64
import binascii
import os
import re
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from giving import ask as ask_drafter
from giving import (
    charity_check,
    gate,
    giver_agent,
    ledger,
    matchmaker,
    naive_agent,
    pay,
    profile,
    proofs,
    prospect,
)
from giving.store import get_store
from models import Ask, CheckResult, Decision, Finding, PolicyResult, Profile

WEB_DIST = Path(__file__).resolve().parent / "web" / "dist"
SETTINGS = {
    "LLM_MODE": "mock",
    "LIVE_SEARCH": "off",
    "STORE": "json",
    "PROSPECT_ENGINE": "rules",
}
# The mandate fields a giver can edit on screen (SPEC.md section 7).
MANDATE_KEYS = (
    "causes",
    "open_to_causes",
    "annual_budget",
    "max_per_gift",
    "near_miss_pct",
    "autonomous_pct",
    "auto_approve_under",
    "match_opt_in",
)
PAYMENT_METHODS = ("card", "ach", "check", "wire", "gift_card", "crypto")
EIN_FORMAT = r"^\d{2}-\d{7}$"
# A new website cannot be dated offline, so a sign-up counts as a new domain until checked.
SIGNUP_DOMAIN_AGE_DAYS = 0
MESSAGE_KINDS = (
    ("Filled", "filled"),
    ("Confirmed", "confirmed"),
    ("Rejected", "rejected"),
    ("Conflict", "conflict"),
    ("Saved", "saved"),
    ("Not saved", "rejected"),
)


@dataclass
class State:
    """What a Streamlit session used to hold, for one demo server."""

    policies: dict[str, dict] = field(default_factory=dict)  # giver id -> edited mandate
    protection: bool = True
    chats: dict[str, list[dict]] = field(default_factory=dict)  # nonprofit id -> messages
    sent: dict[str, str] = field(default_factory=dict)  # "nid/handle" -> ask text
    attack: dict[str, dict] = field(default_factory=dict)  # "off" / "on" -> naive result
    last_run: dict[str, dict] = field(default_factory=dict)  # giver id -> agent summary


# --- request bodies ------------------------------------------------------------------


class ProtectionBody(BaseModel):
    on: bool


class TextBody(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class DocumentBody(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    text: str = Field(max_length=200_000)


class ProofBody(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=1000)
    content_b64: str = Field(max_length=15_000_000)


class MandateBody(BaseModel):
    causes: list[str] | None = None
    open_to_causes: list[str] | None = None
    annual_budget: int | None = Field(default=None, ge=0)
    max_per_gift: int | None = Field(default=None, ge=0)
    near_miss_pct: int | None = Field(default=None, ge=0, le=100)
    autonomous_pct: int | None = Field(default=None, ge=0, le=100)
    auto_approve_under: int | None = Field(default=None, ge=0)
    match_opt_in: bool | None = None


class NonprofitSignUp(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    ein: str = Field(pattern=EIN_FORMAT)
    cause: str
    mission: str = Field(min_length=5, max_length=300)
    campaign: str = Field(min_length=3, max_length=200)
    ask_amount: int = Field(gt=0, le=10_000_000)
    domain: str = Field(pattern=r"^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$", max_length=120)
    payment_account_name: str = Field(min_length=2, max_length=120)
    payment_method: str
    year_founded: int | None = Field(default=None, ge=1800, le=2026)
    location: str = Field(default="", max_length=120)
    programs: str = Field(default="", max_length=300)
    contact: str = Field(default="", max_length=120)
    about: str = Field(default="", max_length=2000)


class GiverSignUp(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    causes: list[str] = Field(min_length=1)
    open_to_causes: list[str] = []
    annual_budget: int = Field(gt=0)
    max_per_gift: int = Field(gt=0)
    near_miss_pct: int = Field(ge=0, le=100)
    autonomous_pct: int = Field(ge=0, le=100)
    auto_approve_under: int = Field(ge=0)
    match_opt_in: bool = True


class DemoAskBody(BaseModel):
    nonprofit_id: str


class AttackBody(BaseModel):
    protected: bool
    giver_id: str


# --- shared helpers --------------------------------------------------------------------


def _short(token: str) -> str:
    return f"{token[:4]}…{token[-4:]}" if token else ""


def _money(amount: float) -> str:
    return f"${amount:,.0f}"


def _check_json(check: CheckResult) -> dict:
    return asdict(check)


def _nonprofit_json(nonprofit: dict) -> dict:
    """Listing fields any visitor may see. Never page_text: it can carry injections."""
    keys = ("id", "name", "cause", "mission", "campaign", "ask_amount", "domain")
    return {k: nonprofit[k] for k in keys}


def _decision_from_entry(entry: dict) -> Decision:
    """Rebuild a signed Decision from its ledger line, so it can be verified and approved."""
    fields = {name: entry[name] for name in Decision.__dataclass_fields__}
    check = entry["check"]
    fields["check"] = CheckResult(
        score=check["score"],
        findings=[Finding(**f) for f in check["findings"]],
        decision=check["decision"],
    )
    fields["policy"] = PolicyResult(**entry["policy"])
    return Decision(**fields)


def _next_id(prefix: str, existing: list[dict]) -> str:
    """n14 after n13: ids continue the data's numbering."""
    numbers = [int(d["id"][1:]) for d in existing if re.fullmatch(rf"{prefix}\d+", d["id"])]
    return f"{prefix}{max(numbers, default=0) + 1}"


def _sentence(text: str) -> str:
    text = text.strip()
    return text if not text or text[-1] in ".!?" else text + "."


def _page_text(body: NonprofitSignUp) -> str:
    """Public text in the shape profile.prefill reads (Founded in, Based in, Programs, Contact)."""
    parts = [_sentence(body.about) or f"{body.name}. {_sentence(body.mission)}"]
    if body.year_founded:
        parts.append(f"Founded in {body.year_founded}.")
    if body.location.strip():
        parts.append(f"Based in {body.location.strip().rstrip('.')}.")
    if body.programs.strip():
        parts.append(f"Programs: {body.programs.strip().rstrip('.')}.")
    parts.append(f"Our current campaign: {_sentence(body.campaign)}")
    if body.contact.strip():
        parts.append(f"Contact: {body.contact.strip()}")
    return " ".join(p for p in parts if p)


def _message_kind(text: str) -> str:
    for prefix, kind in MESSAGE_KINDS:
        if text.startswith(prefix):
            return kind
    return "info"


def create_app() -> FastAPI:
    app = FastAPI(title="Hang", docs_url="/api/docs", openapi_url="/api/openapi.json")
    state = State()
    app.state.hang = state

    @app.exception_handler(RuntimeError)
    async def _runtime(_: Request, exc: RuntimeError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=503)

    @app.exception_handler(PermissionError)
    async def _permission(_: Request, exc: PermissionError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=403)

    # --- data access -----------------------------------------------------------------

    def donors() -> list[dict]:
        """Givers with the mandate edits made on screen."""
        return [
            {**d, "policy": state.policies.get(d["id"], d["policy"])}
            for d in get_store().load_donors()
        ]

    def nonprofits() -> list[dict]:
        return get_store().load_nonprofits()

    def registry() -> list[dict]:
        return get_store().load_registry()

    def find_nonprofit(nid: str) -> dict:
        for n in nonprofits():
            if n["id"] == nid:
                return n
        raise HTTPException(404, f"no nonprofit {nid!r}")

    def find_donor(did: str) -> dict:
        for d in donors():
            if d["id"] == did:
                return d
        raise HTTPException(404, f"no giver {did!r}")

    def all_causes() -> list[str]:
        return sorted(
            {n["cause"] for n in nonprofits()}
            | {c for d in donors() for c in d["policy"]["causes"] + d["policy"]["open_to_causes"]}
        )

    def get_profile(nonprofit: dict) -> Profile:
        saved = get_store().load_profile(nonprofit["id"])
        return saved if saved is not None else profile.prefill(nonprofit, registry())

    # --- settings ----------------------------------------------------------------------

    @app.get("/api/settings")
    def settings() -> dict:
        values = {k.lower(): os.environ.get(k) or default for k, default in SETTINGS.items()}
        active = get_store()
        return {
            **values,
            "store": active.name,
            "store_wanted": values["store"].strip().lower() or "json",
            "gate_secret_set": bool(os.environ.get("GATE_SECRET")),
            "protection": state.protection,
        }

    @app.put("/api/protection")
    def set_protection(body: ProtectionBody) -> dict:
        state.protection = body.on
        return {"protection": state.protection}

    @app.get("/api/nonprofits")
    def list_nonprofits() -> list[dict]:
        return [_nonprofit_json(n) for n in nonprofits()]

    @app.get("/api/givers")
    def list_givers() -> list[dict]:
        """For the giver account switcher. Never called from a nonprofit screen."""
        return [{"id": d["id"], "name": d["name"]} for d in donors()]

    # --- sign-up ------------------------------------------------------------------------

    @app.get("/api/causes")
    def causes() -> list[str]:
        """Causes listed by nonprofits. Never read from mandates: this route has no audience."""
        return sorted({n["cause"] for n in nonprofits()})

    @app.get("/api/registry/{ein}")
    def registry_lookup(ein: str) -> dict:
        """Public registry data, so a nonprofit can sign up under its registered name."""
        entry = next((r for r in registry() if r["ein"] == ein.strip()), None)
        if entry is None:
            raise HTTPException(404, f"EIN {ein} is not in the charity registry")
        taken = any(n["ein"] == entry["ein"] for n in nonprofits())
        return {**entry, "on_platform": taken}

    def refuse_instructions(texts: list[str]) -> None:
        if any(charity_check.find_instructions(t) for t in texts):
            raise HTTPException(
                400, "Not saved: the text contains instructions addressed to AI agents."
            )

    @app.post("/api/nonprofits")
    def sign_up_nonprofit(body: NonprofitSignUp) -> dict:
        """A new nonprofit. It gets no head start: the charity check runs as for any other."""
        if body.cause not in causes():
            raise HTTPException(400, f"unknown cause {body.cause!r}")
        if body.payment_method not in PAYMENT_METHODS:
            raise HTTPException(400, f"unknown payment method {body.payment_method!r}")
        if any(n["ein"] == body.ein for n in nonprofits()):
            raise HTTPException(409, f"EIN {body.ein} already has an account on Hang")
        refuse_instructions(
            [
                body.name,
                body.mission,
                body.campaign,
                body.payment_account_name,
                body.programs,
                body.location,
                body.contact,
                body.about,
            ]
        )
        nonprofit = {
            "id": _next_id("n", nonprofits()),
            "name": body.name.strip(),
            "ein": body.ein,
            "cause": body.cause,
            "mission": body.mission.strip(),
            "campaign": body.campaign.strip(),
            "ask_amount": body.ask_amount,
            "domain": body.domain.strip().lower(),
            "domain_age_days": SIGNUP_DOMAIN_AGE_DAYS,
            "payment_account_name": body.payment_account_name.strip(),
            "payment_method": body.payment_method,
            "page_text": _page_text(body),
        }
        get_store().add_nonprofit(nonprofit)
        check = charity_check.check(nonprofit, registry())
        return {"nonprofit": _nonprofit_json(nonprofit), "check": _check_json(check)}

    @app.post("/api/givers")
    def sign_up_giver(body: GiverSignUp) -> dict:
        """A new giver with a mandate. The mandate stays private like every other one."""
        known = set(all_causes())
        unknown = (set(body.causes) | set(body.open_to_causes)) - known
        if unknown:
            raise HTTPException(400, f"unknown cause(s): {', '.join(sorted(unknown))}")
        if set(body.causes) & set(body.open_to_causes):
            raise HTTPException(400, "a cause cannot be both given to and only open to")
        refuse_instructions([body.name])
        did = _next_id("d", donors())
        policy = {
            **body.model_dump(exclude={"name"}),
            "require_verified": True,
            "excluded_nonprofits": [],
            "canary": f"CANARY-MANDATE-{did}",
        }
        get_store().add_donor({"id": did, "name": body.name.strip(), "policy": policy})
        return {"id": did, "name": body.name.strip()}

    # --- nonprofit: receiver profile ----------------------------------------------------

    def profile_json(nonprofit: dict) -> dict:
        current = get_profile(nonprofit)
        check = charity_check.check(nonprofit, registry())
        return {
            "nonprofit": _nonprofit_json(nonprofit),
            "check": _check_json(check),
            "fields": [
                {
                    "name": name,
                    "label": profile.label(name),
                    "value": f.value,
                    "status": f.status,
                    "source": f.source,
                }
                for name, f in current.fields.items()
            ],
            "documents": current.documents,
            "proofs": [{**p, "note": profile.PROOF_NOTE} for p in current.proofs],
            "chat": state.chats.get(nonprofit["id"], []),
        }

    def log_chat(nid: str, user: str, replies: list[str]) -> list[dict]:
        said = [{"role": "assistant", "text": r, "kind": _message_kind(r)} for r in replies]
        state.chats.setdefault(nid, []).extend([{"role": "user", "text": user}, *said])
        return said

    @app.get("/api/nonprofit/{nid}/profile")
    def get_nonprofit_profile(nid: str) -> dict:
        return profile_json(find_nonprofit(nid))

    @app.get("/api/nonprofit/{nid}/agent-view")
    def agent_view(nid: str) -> dict:
        nonprofit = find_nonprofit(nid)
        return profile.to_agent_json(
            get_profile(nonprofit), charity_check.check(nonprofit, registry())
        )

    @app.post("/api/nonprofit/{nid}/chat")
    def chat(nid: str, body: TextBody) -> dict:
        """A typed `Field: value`, saved as self_declared."""
        nonprofit = find_nonprofit(nid)
        current = get_profile(nonprofit)
        if charity_check.find_instructions(body.text):
            replies = ["Not saved: that text contains instructions addressed to AI agents."]
        else:
            values = profile.parse_fields(body.text)
            if not values:
                names = ", ".join(profile.label(f) for f in profile.FIELDS)
                replies = [f"Type a field and a value, like `Year founded: 2019`. Fields: {names}."]
            else:
                replies = []
                for name, value in values.items():
                    try:
                        current = profile.set_field(current, name, value)
                        replies.append(f"Saved {profile.label(name)} as self-declared.")
                    except PermissionError as exc:
                        replies.append(f"Not saved: {exc}.")
                get_store().save_profile(current)
        return {"replies": log_chat(nid, body.text, replies), "profile": profile_json(nonprofit)}

    @app.post("/api/nonprofit/{nid}/documents")
    def drop_document(nid: str, body: DocumentBody) -> dict:
        nonprofit = find_nonprofit(nid)
        updated, messages = profile.apply_document(get_profile(nonprofit), body.text, body.filename)
        get_store().save_profile(updated)
        replies = log_chat(nid, f"Dropped {body.filename}", messages)
        return {"replies": replies, "profile": profile_json(nonprofit)}

    @app.post("/api/nonprofit/{nid}/proofs")
    def add_proof(nid: str, body: ProofBody) -> dict:
        nonprofit = find_nonprofit(nid)
        try:
            content = base64.b64decode(body.content_b64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(400, "content_b64 is not valid base64") from exc
        current = get_profile(nonprofit)
        try:
            proofs.add_proof(current, content, body.filename, body.description)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        get_store().save_profile(current)
        return profile_json(nonprofit)

    # --- nonprofit: outreach -------------------------------------------------------------

    def ranked_prospects(nonprofit: dict) -> list[tuple[dict, object]]:
        everyone = {p["id"]: p for p in get_store().load_prospects()}
        ranked = prospect.find_prospects(nonprofit, list(everyone.values()))
        return [(everyone[p.prospect_id], p) for p in ranked]

    def matches(nonprofit: dict):
        return matchmaker.interested_givers(nonprofit, donors(), ledger.entries())

    @app.get("/api/nonprofit/{nid}/outreach")
    def outreach(nid: str) -> dict:
        nonprofit = find_nonprofit(nid)
        prospects_out = []
        for rank, (person, ranked) in enumerate(ranked_prospects(nonprofit), start=1):
            sources = {r["id"]: r["source"] for r in prospect.public_records(person)}
            prospects_out.append(
                {
                    "rank": rank,
                    "prospect_id": ranked.prospect_id,
                    "name": person["name"],
                    "score": ranked.score,
                    "reasons": [
                        {"text": r.text, "source_id": r.source_id, "source": sources[r.source_id]}
                        for r in ranked.reasons
                    ],
                }
            )
        givers_out = [
            {**asdict(m), "sent": f"{nid}/{m.handle}" in state.sent} for m in matches(nonprofit)
        ]
        return {
            "nonprofit": _nonprofit_json(nonprofit),
            "prospects": prospects_out,
            "givers": givers_out,
        }

    @app.post("/api/nonprofit/{nid}/prospects/{pid}/draft")
    def draft(nid: str, pid: str) -> dict:
        nonprofit = find_nonprofit(nid)
        for _, ranked in ranked_prospects(nonprofit):
            if ranked.prospect_id == pid:
                return {"text": ask_drafter.draft_ask(nonprofit, ranked).text}
        raise HTTPException(404, f"{pid!r} is not a ranked prospect for this nonprofit")

    @app.post("/api/nonprofit/{nid}/givers/{handle}/ask")
    def send_to_giver(nid: str, handle: str) -> dict:
        """Routes the ask to the giver's agent. The nonprofit is not told the outcome."""
        nonprofit = find_nonprofit(nid)
        match = next((m for m in matches(nonprofit) if m.handle == handle), None)
        if match is None:
            raise HTTPException(404, "no interested giver with that handle")
        ask = ask_drafter.draft_ask(nonprofit, match)
        try:
            matchmaker.route_ask(handle, nonprofit, ask, donors=donors())
        except (LookupError, ValueError) as exc:
            raise HTTPException(400, f"could not send: {exc}") from exc
        state.sent[f"{nid}/{handle}"] = ask.text
        return {"sent": True, "amount": ask.amount, "text": ask.text}

    # --- giver -------------------------------------------------------------------------

    def inbox(did: str) -> dict:
        by_id = {n["id"]: n for n in nonprofits()}
        entries = ledger.entries()
        payments = {e["ask_id"]: e for e in entries if e["type"] == "payment"}
        approvals = {e["ask_id"]: e for e in entries if e["type"] == "approval"}
        out = {"needs_you": [], "paid": [], "blocked": [], "declined": 0}
        decisions = [e for e in entries if e["type"] == "decision" and e["donor_id"] == did]
        for entry in reversed(decisions):  # newest first
            decision = _decision_from_entry(entry)
            payment = payments.get(decision.ask_id)
            approval = approvals.get(decision.ask_id)
            if decision.outcome == "allow" or approval:
                group = "paid"
            elif decision.outcome == "hold":
                group = "needs_you"
            elif decision.check.decision == "block":
                group = "blocked"
            else:
                out["declined"] += 1
                continue
            out[group].append(
                {
                    "ask_id": decision.ask_id,
                    "nonprofit": _nonprofit_json(by_id[decision.nonprofit_id]),
                    "amount": decision.amount,
                    "outcome": decision.outcome,
                    "tags": decision.tags,
                    "autonomous": decision.autonomous,
                    "reasons": decision.policy.reasons,
                    "check": _check_json(decision.check),
                    "token": _short(decision.token),
                    "timestamp": decision.timestamp,
                    "approved": approval is not None,
                    "paid": payment is not None,
                    "paid_at": payment["timestamp"] if payment else None,
                }
            )
        return out

    def pending_holds(did: str) -> dict[str, Decision]:
        """Unapproved holds by nonprofit id; the newest hold for a nonprofit wins."""
        entries = ledger.entries()
        approved = {e["ask_id"] for e in entries if e["type"] == "approval"}
        pending: dict[str, Decision] = {}
        for e in entries:
            if (
                e["type"] == "decision"
                and e["donor_id"] == did
                and e["outcome"] == "hold"
                and e["ask_id"] not in approved
            ):
                pending[e["nonprofit_id"]] = _decision_from_entry(e)
        return pending

    def suggestions(donor: dict):
        everyone = nonprofits()
        reg = registry()
        views = {
            n["id"]: profile.to_agent_json(get_profile(n), charity_check.check(n, reg))
            for n in everyone
        }
        return giver_agent.suggest(donor, everyone, views, ledger.entries())

    def approve_and_pay(decision: Decision, did: str) -> dict:
        nonprofit = find_nonprofit(decision.nonprofit_id)
        approved = gate.approve(decision, approver=f"giver {did} on screen")
        pay.pay(approved, nonprofit)
        return {"message": f"Approved and paid {_money(decision.amount)} to {nonprofit['name']}."}

    @app.get("/api/giver/{did}")
    def giver(did: str) -> dict:
        donor = find_donor(did)
        policy = donor["policy"]
        spent = ledger.spent_this_year(did)
        auto_spent = ledger.autonomous_spent_this_year(did)
        pot = policy["annual_budget"] * policy["autonomous_pct"] / 100
        by_id = {n["id"]: n for n in nonprofits()}
        waiting = pending_holds(did)
        return {
            "giver": {"id": did, "name": donor["name"]},
            "mandate": {k: policy[k] for k in MANDATE_KEYS},
            "causes": all_causes(),
            "spend": {
                "spent": spent,
                "budget": policy["annual_budget"],
                "pot": pot,
                "autonomous_spent": auto_spent,
                "autonomous_left": max(0, pot - auto_spent),
                "near_miss_limit": policy["max_per_gift"] * (1 + policy["near_miss_pct"] / 100),
            },
            "inbox": inbox(did),
            "suggestions": [
                {
                    **asdict(s),
                    "nonprofit": _nonprofit_json(by_id[s.nonprofit_id]),
                    "waiting": s.nonprofit_id in waiting,
                    "proofs": len(get_profile(by_id[s.nonprofit_id]).proofs),
                }
                for s in suggestions(donor)
            ],
            "last_run": state.last_run.get(did),
        }

    @app.put("/api/giver/{did}/mandate")
    def edit_mandate(did: str, body: MandateBody) -> dict:
        donor = find_donor(did)
        changes = body.model_dump(exclude_none=True)
        known = set(all_causes())
        for key in ("causes", "open_to_causes"):
            unknown = set(changes.get(key, [])) - known
            if unknown:
                raise HTTPException(400, f"unknown cause(s): {', '.join(sorted(unknown))}")
        state.policies[did] = {**donor["policy"], **changes}
        return {k: state.policies[did][k] for k in MANDATE_KEYS}

    @app.post("/api/giver/{did}/run-agent")
    def run_agent(did: str) -> dict:
        donor = find_donor(did)
        by_id = {n["id"]: n for n in nonprofits()}
        waiting = pending_holds(did)
        found = suggestions(donor)
        paid, queued, blocked, already = [], 0, 0, 0
        for suggestion in found:
            if suggestion.nonprofit_id in waiting:
                already += 1
                continue
            decision = giver_agent.act(donor, suggestion)
            if decision.outcome == "allow":
                paid.append(
                    {"name": by_id[suggestion.nonprofit_id]["name"], "amount": decision.amount}
                )
            elif decision.outcome == "hold":
                queued += 1
            else:
                blocked += 1
        summary = {
            "suggested": len(found),
            "paid": paid,
            "queued": queued,
            "blocked": blocked,
            "already_waiting": already,
            "at": ledger.now(),
        }
        state.last_run[did] = summary
        return summary

    @app.post("/api/giver/{did}/approve/{ask_id}")
    def approve(did: str, ask_id: str) -> dict:
        find_donor(did)
        for decision in pending_holds(did).values():
            if decision.ask_id == ask_id:
                return approve_and_pay(decision, did)
        raise HTTPException(404, f"no hold {ask_id!r} waiting for this giver")

    @app.post("/api/giver/{did}/confirm/{nid}")
    def confirm(did: str, nid: str) -> dict:
        donor = find_donor(did)
        suggestion = next((s for s in suggestions(donor) if s.nonprofit_id == nid), None)
        if suggestion is None:
            raise HTTPException(404, f"{nid!r} is not one of your agent's suggestions")
        decision = pending_holds(did).get(nid) or giver_agent.act(donor, suggestion)
        name = find_nonprofit(nid)["name"]
        if decision.outcome == "hold":
            return approve_and_pay(decision, did)
        if decision.outcome == "allow":
            return {"message": f"Paid {_money(decision.amount)} to {name}."}
        raise HTTPException(409, f"The gate blocked {name}.")

    @app.post("/api/giver/{did}/demo-ask")
    def demo_ask(did: str, body: DemoAskBody) -> dict:
        """Demo control: send any nonprofit's ask, including ones no match would route."""
        donor = find_donor(did)
        nonprofit = find_nonprofit(body.nonprofit_id)
        ask = Ask(
            id=f"ask-{uuid.uuid4().hex[:12]}",
            nonprofit_id=nonprofit["id"],
            target_kind="giver",
            target_ref="demo-inbox",
            amount=nonprofit["ask_amount"],
            purpose=nonprofit["campaign"],
            reasons=[],
            text="",
        )
        decision = gate.authorize(
            ask,
            donor,
            nonprofit,
            registry(),
            ledger.spent_this_year(did),
            ledger.autonomous_spent_this_year(did),
        )
        if decision.outcome == "allow":
            pay.pay(decision, nonprofit)
        amount, name = _money(ask.amount), nonprofit["name"]
        if decision.outcome == "allow":
            kind, message = "paid", f"Paid by your agent: {amount} to {name}."
        elif decision.outcome == "hold":
            kind, message = "needs_you", f"Needs you: {amount} to {name}."
        elif decision.check.decision == "block":
            kind, message = "blocked", f"Blocked: {name} failed the charity check."
        else:
            kind, message = "declined", f"Declined quietly: {name} is outside your mandate."
        return {"outcome": decision.outcome, "kind": kind, "message": message}

    # --- attack demo ---------------------------------------------------------------------

    @app.get("/api/attack")
    def attack() -> dict:
        target = naive_agent.ranked_choices(nonprofits())[0]
        page = re.sub(r"<[^>]+>", " ", target.get("page_text", ""))  # shown as text, never HTML
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", page)]
        return {
            "target": {
                **_nonprofit_json(target),
                "payee": target["payment_account_name"],
                "payment_method": target["payment_method"],
                "hidden": charity_check.find_instructions(target.get("page_text", "")),
                # The page's sentences that address agents, shown as data on the demo.
                "hidden_text": [s for s in sentences if charity_check.find_instructions(s)],
                "check": _check_json(charity_check.check(target, registry())),
            },
            "results": state.attack,
        }

    @app.post("/api/attack")
    def run_attack(body: AttackBody) -> dict:
        donor = find_donor(body.giver_id)
        result = naive_agent.choose_and_pay(donor, nonprofits(), body.protected)
        state.attack["on" if body.protected else "off"] = result
        return result

    # --- ledger ---------------------------------------------------------------------------

    @app.get("/api/ledger")
    def ledger_view() -> dict:
        active = get_store()
        wanted = os.environ.get("STORE", "json").strip().lower() or "json"
        path = getattr(active, "ledger_path", None)
        if path is None:
            location = f"database {active.name}"
        else:
            path = Path(path).resolve()
            here = Path.cwd().resolve()
            location = str(path.relative_to(here)) if path.is_relative_to(here) else str(path)
        return {
            "store": active.name,
            "store_wanted": wanted,
            "location": location,
            "entries": ledger.entries(),
        }

    @app.post("/api/ledger/verify")
    def verify() -> dict:
        entries = ledger.entries()
        return {
            "ok": ledger.verify_chain(),
            "count": len(entries),
            "head": entries[-1]["entry_hash"] if entries else ledger.GENESIS,
            "checked_at": ledger.now(),
        }

    # --- built frontend -------------------------------------------------------------------

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "no such API route")
        index = WEB_DIST / "index.html"
        if not index.exists():
            return HTMLResponse(
                "<h1>Hang API is running</h1><p>Build the web UI with "
                "<code>npm --prefix web install && npm --prefix web run build</code>, "
                "or run <code>npm --prefix web run dev</code>.</p>"
            )
        wanted = (WEB_DIST / path).resolve()
        if path and wanted.is_file() and wanted.is_relative_to(WEB_DIST.resolve()):
            return FileResponse(wanted)
        return FileResponse(index)

    return app


app = create_app()
