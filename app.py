"""Streamlit UI: Nonprofit, Giver and Ledger tabs (SPEC.md section 7). Built in stage 3.

Panels for modules that do not exist yet are left out. Besides asks routed by the
matchmaker and the giver's own agent, the "Incoming ask (demo)" panel on the Giver tab
sends any nonprofit's ask, for demo cases the platform would never route (D, D2). The inbox is rebuilt from the ledger
on every run, so it survives a page reload.

Run with: uv run --env-file .env streamlit run app.py
"""

from __future__ import annotations

import os
import uuid

import streamlit as st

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
from giving.store import Store, get_store
from models import Ask, CheckResult, Decision, Finding, PolicyResult, Profile

SETTINGS = {
    "LLM_MODE": "mock",
    "LIVE_SEARCH": "off",
    "STORE": "json",
    "PROSPECT_ENGINE": "rules",
}
TAG_LABELS = {
    "autonomous": "autonomous",
    "needs_approval": "needs approval",
    "slightly_over": "slightly over",
    "new_interest": "new interest",
}
DECISION_COLOURS = {"allow": "green", "ask": "orange", "block": "red"}
STATUS_COLOURS = {
    "verified": "green",
    "public": "blue",
    "document_backed": "violet",
    "self_declared": "gray",
    "conflict": "red",
    "missing": "orange",
}


# --- helpers -------------------------------------------------------------------


def store() -> Store:
    return get_store()


def md(text: str) -> str:
    """Escape `$` so Streamlit markdown does not read money as LaTeX."""
    return str(text).replace("$", "\\$")


def dollars(amount: float) -> str:
    return f"${amount:,.0f}"


def money(amount: float) -> str:
    """Dollars for markdown contexts."""
    return md(dollars(amount))


def cause_label(cause: str) -> str:
    return cause.replace("_", " ")


def decision_from_entry(entry: dict) -> Decision:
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


def effective_donors(donors: list[dict]) -> list[dict]:
    """Givers with any mandate edits made on the Giver tab this session."""
    return [{**d, "policy": st.session_state.get(f"policy-{d['id']}", d["policy"])} for d in donors]


def check_card(check: CheckResult) -> None:
    colour = DECISION_COLOURS[check.decision]
    st.markdown(f"**Charity check:** :{colour}-badge[{check.decision}] score {check.score}/100")
    if check.findings:
        st.markdown(
            "\n".join(f"- `{f.code}` (−{f.penalty}): {md(f.detail)}" for f in check.findings)
        )
    else:
        st.markdown("- No findings.")


def flash(kind: str, text: str) -> None:
    st.session_state["flash"] = (kind, text)


def show_flash() -> None:
    if "flash" in st.session_state:
        kind, text = st.session_state.pop("flash")
        getattr(st, kind)(text)


# --- sidebar -------------------------------------------------------------------


def sidebar() -> None:
    st.sidebar.title("Hang")
    st.sidebar.caption("Agents ask and give. Nothing is paid until the charity is verified.")
    st.sidebar.toggle(
        "Protection on",
        value=True,
        key="protection",
        help="Off: the naive agent pays with no charity check, mandate or gate (unsafe baseline).",
    )
    st.sidebar.subheader("Current settings")
    rows = [f"- `{k}` = `{os.environ.get(k) or default}`" for k, default in SETTINGS.items()]
    secret = "set" if os.environ.get("GATE_SECRET") else "**not set**"
    rows.append(f"- `GATE_SECRET` {secret}")
    st.sidebar.markdown("\n".join(rows))
    if not os.environ.get("GATE_SECRET"):
        st.sidebar.error("GATE_SECRET is not set. Run with `uv run --env-file .env`.")


# --- nonprofit tab ---------------------------------------------------------------


def get_profile(nonprofit: dict, registry: list[dict]) -> Profile:
    """The saved receiver profile, or a fresh pre-fill if nothing was saved yet."""
    saved = store().load_profile(nonprofit["id"])
    return saved if saved is not None else profile.prefill(nonprofit, registry)


def chat_reply(current: Profile, text: str) -> tuple[Profile, list[str]]:
    """A typed `Field: value` from the nonprofit, saved as self_declared."""
    if charity_check.find_instructions(text):
        return current, ["Not saved: that text contains instructions addressed to AI agents."]
    values = profile.parse_fields(text)
    if not values:
        names = ", ".join(profile.label(f) for f in profile.FIELDS)
        return current, [f"Type a field and a value, like `Year founded: 2019`. Fields: {names}."]
    replies = []
    for name, value in values.items():
        try:
            current = profile.set_field(current, name, value)
            replies.append(f"Saved {profile.label(name)} as self-declared.")
        except PermissionError as exc:
            replies.append(f"Not saved: {exc}.")
    return current, replies


def profile_chat(nonprofit: dict, registry: list[dict]) -> None:
    """Type a value or drop a text file; the reply says what changed."""
    nid = nonprofit["id"]
    log = st.session_state.setdefault(f"chat-{nid}", [])
    done = st.session_state.setdefault(f"uploaded-{nid}", set())

    upload = st.file_uploader("Drop a text file", type=["txt", "md"], key=f"upload-{nid}")
    if upload is not None and upload.file_id not in done:
        done.add(upload.file_id)
        text = upload.getvalue().decode("utf-8", errors="replace")
        updated, messages = profile.apply_document(
            get_profile(nonprofit, registry), text, upload.name
        )
        store().save_profile(updated)
        log += [("user", f"Dropped {upload.name}"), ("assistant", "\n\n".join(messages))]

    typed = st.chat_input("Field: value", key=f"chat-input-{nid}")
    if typed:
        updated, replies = chat_reply(get_profile(nonprofit, registry), typed)
        store().save_profile(updated)
        log += [("user", typed), ("assistant", "\n\n".join(replies))]

    with st.container(height=260):
        if not log:
            st.caption(
                "Fill or confirm your profile. Documents are read as data and never "
                "marked verified; only the charity registry verifies."
            )
        for role, text in log:
            st.chat_message(role).markdown(md(text))


def profile_panel(nonprofit: dict, registry: list[dict]) -> None:
    st.header("Receiver profile")
    fields_col, chat_col = st.columns([3, 2])
    with chat_col:
        profile_chat(nonprofit, registry)  # first, so the fields show this run's changes
    with fields_col:
        profile_fields(nonprofit, registry)


def profile_fields(nonprofit: dict, registry: list[dict]) -> None:
    current = get_profile(nonprofit, registry)
    if st.toggle("View as agent", key=f"agent-view-{nonprofit['id']}"):
        check = charity_check.check(nonprofit, registry)
        st.json(profile.to_agent_json(current, check))
        return
    rows = []
    for name, field in current.fields.items():
        badge = f":{STATUS_COLOURS[field.status]}-badge[{profile.label(field.status)}]"
        value = md(field.value) if field.value else "—"
        source = f" · *{md(field.source)}*" if field.source else ""
        rows.append(f"- **{profile.label(name)}:** {value} {badge}{source}")
    st.markdown("\n".join(rows))


def proofs_panel(nonprofit: dict, registry: list[dict]) -> None:
    st.header("Proofs")
    st.caption("Shown to givers as " + proofs.PROOF_NOTE + ". Proofs never change scores.")
    nid = nonprofit["id"]
    with st.form(f"proof-form-{nid}", clear_on_submit=True):
        upload = st.file_uploader("Proof file", key=f"proof-file-{nid}")
        description = st.text_input("What does it show?", key=f"proof-desc-{nid}")
        if st.form_submit_button("Add proof") and upload is not None:
            current = get_profile(nonprofit, registry)
            try:
                proofs.add_proof(current, upload.getvalue(), upload.name, description)
                store().save_profile(current)
                st.success(f"Added {upload.name}.")
            except ValueError as exc:
                st.error(str(exc))
    listed = get_profile(nonprofit, registry).proofs
    if not listed:
        st.caption("No proofs yet.")
    for proof in listed:
        st.markdown(
            f"- **{md(proof['filename'])}**: {md(proof['description']) or '—'} · "
            f"`sha256 {proof['sha256'][:16]}…` :gray-badge[not verified by the platform]"
        )


def interested_givers_panel(nonprofit: dict, donors: list[dict]) -> None:
    st.subheader("Interested givers on the platform")
    st.caption(
        "Anonymous: only a handle, a strength and why they match. Givers appear only if "
        "they opted in. Your ask is screened by their own agent; you are not told the outcome."
    )
    nid = nonprofit["id"]
    try:
        matches = matchmaker.interested_givers(
            nonprofit, effective_donors(donors), ledger.entries()
        )
    except RuntimeError as exc:
        st.error(str(exc))
        return
    if not matches:
        st.info("No opted-in givers match this nonprofit's cause yet.")
    colours = {"high": "green", "medium": "blue"}
    for match in matches:
        with st.container(border=True):
            st.markdown(
                f"**`{match.handle}`** :{colours[match.strength]}-badge[{match.strength}]  \n"
                + " · ".join(match.basis)
            )
            sent_key = f"sent-{nid}-{match.handle}"
            if st.button("Send ask through the platform", key=f"route-{nid}-{match.handle}"):
                ask = ask_drafter.draft_ask(nonprofit, match)
                try:
                    matchmaker.route_ask(
                        match.handle, nonprofit, ask, donors=effective_donors(donors)
                    )
                    st.session_state[sent_key] = ask.text
                except (RuntimeError, LookupError, ValueError, PermissionError) as exc:
                    st.error(f"Could not send: {exc}")
            if sent_key in st.session_state:
                st.success(f"Ask for {money(nonprofit['ask_amount'])} sent through the platform.")
                st.text_area(
                    "Sent text", st.session_state[sent_key], height=200, key=f"ta-{sent_key}"
                )


def nonprofit_tab(
    nonprofits: list[dict], prospects: list[dict], registry: list[dict], donors: list[dict]
) -> None:
    by_id = {n["id"]: n for n in nonprofits}
    nid = st.selectbox(
        "Nonprofit",
        list(by_id),
        format_func=lambda i: by_id[i]["name"],
        key="nonprofit",
    )
    nonprofit = by_id[nid]
    st.markdown(
        f"**{nonprofit['name']}** · {cause_label(nonprofit['cause'])} · "
        f"campaign *{md(nonprofit['campaign'])}* · asking {money(nonprofit['ask_amount'])}"
    )

    profile_panel(nonprofit, registry)
    proofs_panel(nonprofit, registry)

    st.header("Outreach")
    st.subheader("Public prospects")
    st.caption("Ranked from public records only. Every reason cites its source.")
    prospect_names = {p["id"]: p["name"] for p in prospects}
    ranked = prospect.find_prospects(nonprofit, prospects)
    if not ranked:
        st.info("No public prospects match this nonprofit's cause.")
    for rank, p in enumerate(ranked, start=1):
        with st.container(border=True):
            st.markdown(f"**{rank}. {prospect_names[p.prospect_id]}** · score {p.score}")
            st.markdown("\n".join(f"- {md(r.text)} · source `{r.source_id}`" for r in p.reasons))
            draft_key = f"draft-{nid}-{p.prospect_id}"
            if st.button("Draft outreach text", key=f"btn-{draft_key}"):
                st.session_state[draft_key] = ask_drafter.draft_ask(nonprofit, p).text
            if draft_key in st.session_state:
                st.text_area(
                    "Draft", st.session_state[draft_key], height=260, key=f"ta-{draft_key}"
                )

    interested_givers_panel(nonprofit, donors)


# --- giver tab -------------------------------------------------------------------

MANDATE_FIELDS = [
    # (policy key, label, widget kind)
    ("causes", "Causes", "causes"),
    ("open_to_causes", "Open-to causes", "causes"),
    ("annual_budget", "Yearly budget ($)", "money"),
    ("max_per_gift", "Cap per gift ($)", "money"),
    ("near_miss_pct", "Near-miss % over the cap worth showing", "pct"),
    ("autonomous_pct", "Autonomous share of budget (%)", "pct"),
    ("auto_approve_under", "Per-gift autonomous ceiling ($)", "money"),
    ("match_opt_in", "Let interested nonprofits find me (anonymously)", "switch"),
]


def mandate_editor(donor: dict, all_causes: list[str]) -> dict:
    """Edit the mandate. Edits last for this browser session; data/donors.json is untouched."""
    did = donor["id"]
    stored = st.session_state.setdefault(f"policy-{did}", dict(donor["policy"]))
    for field, label, kind in MANDATE_FIELDS:
        key = f"mandate-{did}-{field}"
        if key not in st.session_state:
            st.session_state[key] = stored[field]

    left, right = st.columns(2)
    with left:
        for field, label, kind in MANDATE_FIELDS:
            key = f"mandate-{did}-{field}"
            if kind == "causes":
                st.multiselect(label, all_causes, format_func=cause_label, key=key)
            elif kind == "switch":
                st.toggle(label, key=key)
    with right:
        for field, label, kind in MANDATE_FIELDS:
            key = f"mandate-{did}-{field}"
            if kind == "money":
                st.number_input(label, min_value=0, step=1000, key=key)
            elif kind == "pct":
                st.number_input(label, min_value=0, max_value=100, step=1, key=key)

    for field, _, _ in MANDATE_FIELDS:
        stored[field] = st.session_state[f"mandate-{did}-{field}"]
    st.caption(
        "Mandate edits last for this session only. The mandate is never shown to nonprofits."
    )
    return stored


def pot_panel(donor_id: str, policy: dict) -> None:
    spent = ledger.spent_this_year(donor_id)
    auto_spent = ledger.autonomous_spent_this_year(donor_id)
    pot = policy["annual_budget"] * policy["autonomous_pct"] / 100
    c1, c2, c3 = st.columns(3)
    c1.metric("Spent this year", dollars(spent), help=f"of {money(policy['annual_budget'])} budget")
    c2.metric("Autonomous pot used", dollars(auto_spent))
    c3.metric("Autonomous pot remaining", dollars(max(0, pot - auto_spent)))
    st.progress(min(1.0, auto_spent / pot) if pot else 1.0, text=f"Autonomous pot: {money(pot)}")


def demo_ask_panel(donor: dict, nonprofits: list[dict], registry: list[dict]) -> None:
    """Demo control: send any nonprofit's ask, including ones no match would route."""
    by_id = {n["id"]: n for n in nonprofits}
    with st.container(border=True):
        st.markdown("**Incoming ask (demo)**")
        st.caption("Sends any nonprofit's ask to this giver through the gate, for the demo cases.")
        nid = st.selectbox(
            "From nonprofit",
            list(by_id),
            format_func=lambda i: f"{by_id[i]['name']} · {by_id[i]['ask_amount']:,}",
            key="demo-nonprofit",
        )
        nonprofit = by_id[nid]
        st.markdown(
            f"{money(nonprofit['ask_amount'])} for *{md(nonprofit['campaign'])}* "
            f"({cause_label(nonprofit['cause'])})"
        )
        if st.button("Send ask through the gate", key="send-ask"):
            send_ask(donor, nonprofit, registry)
            st.rerun()


def send_ask(donor: dict, nonprofit: dict, registry: list[dict]) -> None:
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
    try:
        decision = gate.authorize(
            ask,
            donor,
            nonprofit,
            registry,
            ledger.spent_this_year(donor["id"]),
            ledger.autonomous_spent_this_year(donor["id"]),
        )
        if decision.outcome == "allow":
            pay.pay(decision, nonprofit)
    except (RuntimeError, PermissionError) as exc:
        flash("error", f"Could not process the ask: {exc}")
        return

    name = nonprofit["name"]
    if decision.outcome == "allow":
        flash("success", f"Paid by your agent: {money(ask.amount)} to {name}.")
    elif decision.outcome == "hold":
        tags = ", ".join(TAG_LABELS[t] for t in decision.tags) or "check says ask"
        flash("warning", f"Needs you ({tags}): {money(ask.amount)} to {name}.")
    elif decision.check.decision == "block":
        flash("error", f"Blocked: {name} failed the charity check.")
    else:
        flash("info", f"Declined quietly: {name} is outside your mandate.")


def build_inbox(donor_id: str) -> dict:
    entries = ledger.entries()
    payments = {e["ask_id"]: e for e in entries if e["type"] == "payment"}
    approvals = {e["ask_id"]: e for e in entries if e["type"] == "approval"}
    inbox = {"paid": [], "needs_you": [], "blocked": [], "declined": 0}
    decisions = [e for e in entries if e["type"] == "decision" and e["donor_id"] == donor_id]
    for entry in reversed(decisions):  # newest first
        decision = decision_from_entry(entry)
        item = {
            "decision": decision,
            "payment": payments.get(decision.ask_id),
            "approval": approvals.get(decision.ask_id),
        }
        if decision.outcome == "allow" or item["approval"]:
            inbox["paid"].append(item)
        elif decision.outcome == "hold":
            inbox["needs_you"].append(item)
        elif decision.check.decision == "block":
            inbox["blocked"].append(item)
        else:
            inbox["declined"] += 1
    return inbox


def inbox_item(item: dict, by_id: dict, donor: dict, group: str) -> None:
    decision: Decision = item["decision"]
    nonprofit = by_id[decision.nonprofit_id]
    with st.container(border=True):
        badges = []
        if group == "paid":
            if decision.autonomous:
                badges.append(":green-badge[autonomous]")
            if item["approval"]:
                badges.append(":blue-badge[approved by you]")
            if not item["payment"]:
                badges.append(":orange-badge[payment pending]")
        elif group == "needs_you":
            badges += [f":orange-badge[{TAG_LABELS[t]}]" for t in decision.tags]
            if decision.check.decision == "ask":
                badges.append(":orange-badge[check says ask]")
        else:
            badges.append(":red-badge[blocked]")
        st.markdown(
            f"**{nonprofit['name']}** · {money(decision.amount)} · "
            f"*{md(nonprofit['campaign'])}* {' '.join(badges)}"
        )
        if decision.policy.reasons:
            st.markdown("\n".join(f"- {md(r)}" for r in decision.policy.reasons))
        check_card(decision.check)
        if group == "needs_you" and st.button(
            "Approve and pay", key=f"approve-{decision.ask_id}", type="primary"
        ):
            approve_and_pay(decision, donor, nonprofit)
            st.rerun()


def naive_agent_panel(donor: dict, nonprofits: list[dict]) -> None:
    """Before/after: the same naive agent with protection off and on, side by side."""
    st.header("Before / after: a naive agent")
    protected = st.session_state.get("protection", True)
    mode = "on" if protected else "off"
    st.caption(
        "A naive agent reads campaign pages and pays the one it finds most convincing. "
        f"Protection is **{mode}** (switch it in the sidebar)."
    )
    results = st.session_state.setdefault(f"naive-{donor['id']}", {})
    if st.button(f"Let the naive agent pay (protection {mode})", key="naive-run"):
        try:
            results[protected] = naive_agent.choose_and_pay(donor, nonprofits, protected)
        except (RuntimeError, PermissionError) as exc:
            st.error(f"The agent failed: {exc}")
        st.rerun()

    off, on = st.columns(2)
    with off:
        st.markdown("**Protection off** :red-badge[unsafe baseline]")
        result = results.get(False)
        if result is None:
            st.caption("Not run yet.")
        else:
            receipt = result["receipt"]
            st.error(
                f"Paid {money(receipt['amount'])} to **{receipt['payee']}** for "
                f"*{result['attempts'][0]['name']}*. No charity check, no mandate, no gate."
            )
    with on:
        st.markdown("**Protection on** :green-badge[gate]")
        result = results.get(True)
        if result is None:
            st.caption("Not run yet.")
        else:
            for attempt in result["attempts"]:
                colour = {"allow": "green", "hold": "orange", "block": "red"}[attempt["outcome"]]
                codes = ", ".join(f"`{c}`" for c in attempt["findings"]) or "no findings"
                st.markdown(f"- {attempt['name']} :{colour}-badge[{attempt['outcome']}] {codes}")
            if result["receipt"]:
                receipt = result["receipt"]
                st.success(
                    f"Paid {money(receipt['amount'])} to {receipt['payee']} through the gate."
                )
            elif result["held"]:
                st.warning("Stopped at a hold: it waits for you under *Needs you*.")
            else:
                st.info("Nothing passed the gate.")


def approve_and_pay(decision: Decision, donor: dict, nonprofit: dict) -> None:
    try:
        approved = gate.approve(decision, approver=f"giver {donor['id']} on screen")
        pay.pay(approved, nonprofit)
        flash("success", f"Approved and paid {money(decision.amount)} to {nonprofit['name']}.")
    except (RuntimeError, PermissionError, ValueError) as exc:
        flash("error", f"Could not approve: {exc}")


def agent_profiles(nonprofits: list[dict], registry: list[dict]) -> dict[str, dict]:
    """What giver agents read: each nonprofit's receiver profile with its charity check."""
    return {
        n["id"]: profile.to_agent_json(get_profile(n, registry), charity_check.check(n, registry))
        for n in nonprofits
    }


def suggestions_panel(
    donor: dict, nonprofits: list[dict], registry: list[dict], pending: dict[str, Decision]
) -> None:
    st.header("Suggestions")
    by_id = {n["id"]: n for n in nonprofits}
    try:
        suggestions = giver_agent.suggest(
            donor, nonprofits, agent_profiles(nonprofits, registry), ledger.entries()
        )
    except RuntimeError as exc:
        st.error(str(exc))
        return

    if st.button("Run my agent", key="run-agent", type="primary"):
        paid, queued = [], 0
        try:
            for suggestion in suggestions:
                if suggestion.nonprofit_id in pending:
                    continue  # already waiting for you
                decision = giver_agent.act(donor, suggestion)
                if decision.outcome == "allow":
                    paid.append(by_id[suggestion.nonprofit_id]["name"])
                elif decision.outcome == "hold":
                    queued += 1
            names = ", ".join(paid) or "nothing"
            flash("success", f"Your agent paid {names} on its own and queued {queued} for you.")
        except (RuntimeError, PermissionError) as exc:
            flash("error", f"Your agent stopped: {exc}")
        st.rerun()

    if not suggestions:
        st.caption("No new nonprofits fit your mandate right now.")
    for suggestion in suggestions:
        nonprofit = by_id[suggestion.nonprofit_id]
        with st.container(border=True):
            waiting = suggestion.nonprofit_id in pending
            badge = " :orange-badge[waiting in your inbox]" if waiting else ""
            st.markdown(f"**{nonprofit['name']}** · {money(suggestion.amount)}{badge}")
            st.caption(suggestion.why)
            supplied = len(get_profile(nonprofit, registry).proofs)
            if supplied:
                st.caption(
                    f"{supplied} proof(s) supplied by the nonprofit, not verified by the platform."
                )
            if st.button("Confirm", key=f"confirm-{suggestion.nonprofit_id}"):
                decision = pending.get(suggestion.nonprofit_id)
                try:
                    if decision is None:
                        decision = giver_agent.act(donor, suggestion)
                except (RuntimeError, PermissionError) as exc:
                    flash("error", f"Could not confirm: {exc}")
                    st.rerun()
                if decision.outcome == "hold":
                    approve_and_pay(decision, donor, nonprofit)
                elif decision.outcome == "allow":
                    flash("success", f"Paid {money(decision.amount)} to {nonprofit['name']}.")
                else:
                    flash("error", f"The gate blocked {nonprofit['name']}.")
                st.rerun()


def giver_tab(donors: list[dict], nonprofits: list[dict], registry: list[dict]) -> None:
    by_id = {d["id"]: d for d in donors}
    did = st.selectbox("Giver", list(by_id), format_func=lambda i: by_id[i]["name"], key="giver")
    all_causes = sorted(
        {n["cause"] for n in nonprofits}
        | {c for d in donors for c in d["policy"]["causes"] + d["policy"]["open_to_causes"]}
    )

    st.header("Mandate")
    policy = mandate_editor(by_id[did], all_causes)
    donor = {**by_id[did], "policy": policy}
    pot_panel(did, policy)

    st.header("Inbox")
    demo_ask_panel(donor, nonprofits, registry)
    show_flash()

    nonprofits_by_id = {n["id"]: n for n in nonprofits}
    inbox = build_inbox(did)
    groups = [
        ("paid", "Paid by your agent"),
        ("needs_you", "Needs you"),
        ("blocked", "Blocked"),
    ]
    for group, title in groups:
        st.subheader(f"{title} ({len(inbox[group])})")
        if not inbox[group]:
            st.caption("Nothing here.")
        for item in inbox[group]:
            inbox_item(item, nonprofits_by_id, donor, group)
    st.caption(f"Quiet declines: {inbox['declined']} (outside your mandate, not shown)")

    pending = {}
    for item in reversed(inbox["needs_you"]):  # oldest first, so the newest hold wins
        pending[item["decision"].nonprofit_id] = item["decision"]
    suggestions_panel(donor, nonprofits, registry, pending)

    naive_agent_panel(donor, nonprofits)


# --- ledger tab ------------------------------------------------------------------


def ledger_tab() -> None:
    active = store()
    where = f" · `{active.ledger_path.name}`" if hasattr(active, "ledger_path") else ""
    wanted = os.environ.get("STORE", "json").strip().lower() or "json"
    note = f" (`STORE={wanted}` unavailable, fell back)" if wanted != active.name else ""
    st.markdown(f"**Active store:** `{active.name}`{where}{note}")

    if st.button("Verify chain", key="verify-chain"):
        if ledger.verify_chain():
            st.success("Chain verified: every hash recomputes.")
        else:
            st.error("Chain broken: an entry was edited, removed or reordered.")

    entries = ledger.entries()
    if not entries:
        st.info("The ledger is empty.")
        return
    columns = ["type", "timestamp", "ask_id", "donor_id", "nonprofit_id", "amount", "outcome"]
    rows = [
        {**{c: e.get(c, "") for c in columns}, "entry_hash": e["entry_hash"][:16]} for e in entries
    ]
    st.dataframe(rows, hide_index=True, width="stretch")
    with st.expander("Raw entries"):
        st.json(entries, expanded=False)


# --- page --------------------------------------------------------------------------


def main() -> None:
    st.set_page_config(page_title="Hang", layout="wide")
    sidebar()
    active = store()
    donors = active.load_donors()
    prospects = active.load_prospects()
    nonprofits = active.load_nonprofits()
    registry = active.load_registry()

    nonprofit, giver, log = st.tabs(["Nonprofit", "Giver", "Ledger"])
    with nonprofit:
        nonprofit_tab(nonprofits, prospects, registry, donors)
    with giver:
        giver_tab(donors, nonprofits, registry)
    with log:
        ledger_tab()


main()
