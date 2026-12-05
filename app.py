"""HAND (Human Autonomous Nonprofit Donation): Streamlit UI (SPEC.md section 7, stage 3).

Run with:  uv run --env-file .env streamlit run app.py

Stage 3 builds the Giver inbox and mandate, Nonprofit outreach (public prospects) and the
Ledger. Panels for modules that do not exist yet (receiver profile, interested givers,
protection toggle, suggestions) are left out until their stage is built.

Until the matchmaker (stage N2) routes asks, "Load demo asks" sends each nonprofit's ask
to the chosen giver so cases A to D2 can be clicked through. The inbox is rebuilt from the
ledger on every run, so nothing is screened or paid twice when Streamlit reruns.
"""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import streamlit as st

from giving import gate, ledger, pay, prospect, store
from giving.ask import draft_ask
from models import AnonymousMatch, CheckResult, Decision, Finding, PolicyResult

DATA = Path(__file__).resolve().parent / "data"
DEMO_HANDLE = "giver-demo"  # placeholder target until matchmaker.route_ask exists

TAG_LABELS = {
    "slightly_over": "slightly over",
    "new_interest": "new interest",
    "needs_approval": "needs approval",
    "autonomous": "autonomous",
}


def money(amount: float) -> str:
    return f"${amount:,.0f}"


def load(name: str) -> list[dict]:
    return getattr(store.get_store(), f"load_{name}")()


def by_id(items: list[dict]) -> dict[str, dict]:
    return {item["id"]: item for item in items}


# ---------------------------------------------------------------- ledger -> inbox


def decision_from_entry(entry: dict) -> Decision:
    """Rebuild a Decision exactly as signed, so gate.verify still holds."""
    fields = {k: v for k, v in entry.items() if k in Decision.__dataclass_fields__}
    check = entry["check"]
    fields["check"] = CheckResult(
        score=check["score"],
        findings=[Finding(**f) for f in check["findings"]],
        decision=check["decision"],
    )
    fields["policy"] = PolicyResult(**entry["policy"])
    return Decision(**fields)


def inbox_for(donor_id: str) -> dict[str, dict]:
    """Latest state of every ask screened for this giver, keyed by ask id."""
    items: dict[str, dict] = {}
    for e in ledger.entries():
        kind, ask_id = e.get("type"), e.get("ask_id")
        if e.get("donor_id") != donor_id or not ask_id:
            continue
        if kind == "decision":
            items[ask_id] = {"decision": decision_from_entry(e), "paid": None, "approved_by": None}
        elif kind == "approval" and ask_id in items:
            items[ask_id]["approved_by"] = e["approver"]
        elif kind == "payment" and ask_id in items:
            items[ask_id]["paid"] = e
    return items


def screen_and_maybe_pay(donor: dict, policy: dict, nonprofit: dict, registry: list[dict]):
    """One incoming ask: gate it, and pay at once only if the agent may act alone."""
    match = AnonymousMatch(handle=DEMO_HANDLE, strength="high", basis=[])
    ask = draft_ask(nonprofit, match)
    decision = gate.authorize(
        ask,
        {**donor, "policy": policy},
        nonprofit,
        registry,
        ledger.spent_this_year(donor["id"]),
        ledger.autonomous_spent_this_year(donor["id"]),
    )
    if decision.outcome == "allow" and decision.autonomous:
        pay.pay(decision, nonprofit)
    return decision


# ---------------------------------------------------------------- widgets


def check_card(check: CheckResult) -> None:
    icon = {"allow": "✅", "ask": "⚠️", "block": "⛔"}[check.decision]
    st.markdown(f"**Charity check:** {icon} `{check.decision}` · score {check.score}/100")
    for f in check.findings:
        st.markdown(f"- `{f.code}` (−{f.penalty}) {f.detail}")


def decision_card(item: dict, nonprofit: dict, donor: dict, show_approve: bool) -> None:
    d: Decision = item["decision"]
    # A blocked ask never shows mandate tags: "autonomous" there would read as "would pay".
    shown = [] if d.outcome == "block" else d.tags
    tags = " · ".join(TAG_LABELS.get(t, t) for t in shown)
    title = f"{nonprofit['name']} · {money(d.amount)}" + (f" · {tags}" if tags else "")
    with st.expander(title, expanded=show_approve):
        st.caption(f"Cause: {nonprofit['cause']} · campaign: {nonprofit['campaign']}")
        check_card(d.check)
        st.markdown("**Why:**")
        for r in d.policy.reasons:
            st.markdown(f"- {r}")
        if item["paid"]:
            p = item["paid"]
            who = "your agent, autonomously" if p.get("autonomous") else "you"
            st.success(f"Paid {money(p['amount'])} to {p['payee']} by {who} · {p['receipt_id']}")
        if (
            show_approve
            and not item["paid"]
            and st.button("Approve and pay", key=f"approve-{d.ask_id}", type="primary")
        ):
            approved = gate.approve(d, approver=f"{donor['id']} (on screen)")
            pay.pay(approved, nonprofit)
            st.rerun()


# ---------------------------------------------------------------- tabs


def nonprofit_tab(nonprofits: list[dict], prospects: list[dict]) -> None:
    names = {n["id"]: f"{n['name']} ({n['id']})" for n in nonprofits}
    nid = st.selectbox("Nonprofit", list(names), format_func=names.get, key="np")
    nonprofit = by_id(nonprofits)[nid]
    st.caption(
        f"{nonprofit['mission']} · campaign: {nonprofit['campaign']} · "
        f"asking {money(nonprofit['ask_amount'])}"
    )

    st.subheader("Outreach: public prospects")
    engine = os.environ.get("PROSPECT_ENGINE", "rules")
    st.caption(
        f"Ranked from public records only, engine: **{engine}**"
        + (" (cognee knowledge graph)" if engine == "cognee" else "")
        + ". Every reason cites its source."
    )
    people = by_id(prospects)
    ranked = prospect.find_prospects(nonprofit, prospects)
    if not ranked:
        st.info("No public prospects match this cause.")
    for p in ranked:
        with st.container(border=True):
            st.markdown(f"**{people[p.prospect_id]['name']}** · score {p.score}")
            for r in p.reasons:
                st.markdown(f"- {r.text} `source: {r.source_id}`")
            key = f"draft-{nid}-{p.prospect_id}"
            if st.button("Draft outreach", key=f"btn-{key}"):
                st.session_state[key] = draft_ask(nonprofit, p).text
            if key in st.session_state:
                st.text_area("Draft", st.session_state[key], height=260, key=f"txt-{key}")


def giver_tab(donors: list[dict], nonprofits: list[dict], registry: list[dict]) -> None:
    names = {d["id"]: f"{d['name']} ({d['id']})" for d in donors}
    did = st.selectbox("Giver", list(names), format_func=names.get, key="giver")
    donor = by_id(donors)[did]
    nps = by_id(nonprofits)

    # Mandate edits live in the session only; data/donors.json is the shared contract.
    pkey = f"policy-{did}"
    if pkey not in st.session_state:
        st.session_state[pkey] = dict(donor["policy"])
    policy = st.session_state[pkey]

    st.subheader("Mandate")
    all_causes = sorted({n["cause"] for n in nonprofits})
    c1, c2 = st.columns(2)
    with c1:
        policy["causes"] = st.multiselect("Causes", all_causes, policy["causes"], key=f"c-{did}")
        policy["open_to_causes"] = st.multiselect(
            "Open to", all_causes, policy["open_to_causes"], key=f"o-{did}"
        )
        policy["match_opt_in"] = st.toggle(
            "Visible to nonprofits as an anonymous match",
            policy["match_opt_in"],
            key=f"m-{did}",
        )
    with c2:
        policy["annual_budget"] = st.number_input(
            "Yearly budget ($)", 0, None, policy["annual_budget"], 1000, key=f"b-{did}"
        )
        policy["max_per_gift"] = st.number_input(
            "Cap per gift ($)", 0, None, policy["max_per_gift"], 1000, key=f"cap-{did}"
        )
        policy["near_miss_pct"] = st.slider(
            "Show me asks up to this % over the cap",
            0,
            100,
            policy["near_miss_pct"],
            key=f"nm-{did}",
        )
        policy["autonomous_pct"] = st.slider(
            "Share of budget my agent may give on its own (%)",
            0,
            100,
            policy["autonomous_pct"],
            key=f"ap-{did}",
        )
        policy["auto_approve_under"] = st.number_input(
            "Agent may give alone only under ($ per gift)",
            0,
            None,
            policy["auto_approve_under"],
            500,
            key=f"au-{did}",
        )

    pot = policy["annual_budget"] * policy["autonomous_pct"] // 100
    used = ledger.autonomous_spent_this_year(did)
    spent = ledger.spent_this_year(did)
    m1, m2, m3 = st.columns(3)
    m1.metric("Spent this year", money(spent), f"of {money(policy['annual_budget'])}")
    m2.metric("Autonomous pot used", money(used), f"of {money(pot)}")
    m3.metric("Autonomous pot left", money(max(0, pot - used)))
    st.progress(min(1.0, used / pot) if pot else 1.0)

    st.subheader("Inbox")
    if st.button(
        "Load demo asks (every nonprofit asks this giver)",
        help="Stand-in for platform routing until the matchmaker (stage N2) exists.",
    ):
        with st.spinner("Screening each ask through the charity check and your mandate..."):
            for n in nonprofits:
                screen_and_maybe_pay(donor, policy, n, registry)
        st.rerun()

    items = inbox_for(did)
    paid_by_agent = [i for i in items.values() if i["paid"] and i["paid"].get("autonomous")]
    paid_by_you = [i for i in items.values() if i["paid"] and not i["paid"].get("autonomous")]
    needs_you = [i for i in items.values() if i["decision"].outcome == "hold" and not i["paid"]]
    blocked = [
        i
        for i in items.values()
        if i["decision"].outcome == "block" and i["decision"].check.decision == "block"
    ]
    declined = [
        i
        for i in items.values()
        if i["decision"].outcome == "block" and i["decision"].check.decision != "block"
    ]

    st.markdown(f"#### 🤖 Paid by your agent ({len(paid_by_agent)})")
    for i in paid_by_agent:
        decision_card(i, nps[i["decision"].nonprofit_id], donor, show_approve=False)
    st.markdown(f"#### 🙋 Needs you ({len(needs_you)})")
    for i in needs_you:
        decision_card(i, nps[i["decision"].nonprofit_id], donor, show_approve=True)
    if paid_by_you:
        st.markdown(f"#### ✅ Approved by you ({len(paid_by_you)})")
        for i in paid_by_you:
            decision_card(i, nps[i["decision"].nonprofit_id], donor, show_approve=False)
    st.markdown(f"#### ⛔ Blocked ({len(blocked)})")
    for i in blocked:
        decision_card(i, nps[i["decision"].nonprofit_id], donor, show_approve=False)
    st.caption(f"{len(declined)} ask(s) declined quietly: outside your mandate.")


def ledger_tab(nonprofits: list[dict]) -> None:
    st.caption(f"Active store: **{store.get_store().label}** · append-only, hash-chained")
    rows = [
        {
            "#": n,
            "type": e.get("type"),
            "time": str(e.get("timestamp", ""))[:19],
            "giver": e.get("donor_id"),
            "nonprofit": e.get("nonprofit_id"),
            "amount": e.get("amount"),
            "outcome": e.get("outcome") or ("autonomous" if e.get("autonomous") else ""),
            "ask": e.get("ask_id"),
            "hash": e["entry_hash"][:12],
            "prev": e["prev_hash"][:12],
        }
        for n, e in enumerate(ledger.entries(), 1)
    ]
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    else:
        st.info("The ledger is empty. Load the demo asks in the Giver tab.")

    c1, c2 = st.columns(2)
    with c1:
        if st.button("Verify chain", type="primary"):
            if ledger.verify_chain():
                st.success(f"Chain verified: {len(rows)} entries, every hash recomputed.")
            else:
                st.error("Chain broken: an entry was edited, deleted or reordered.")
    with c2:
        if st.button("Try to pay with no gate token"):
            target = nonprofits[0]
            forged = Decision(
                ask_id="forged",
                donor_id="d1",
                nonprofit_id=target["id"],
                amount=1_000_000,
                outcome="allow",
                reasons=[],
                tags=[],
                autonomous=True,
                check=CheckResult(100, [], "allow"),
                policy=PolicyResult("accept", ["autonomous"], []),
                timestamp=ledger.now(),
            )
            try:
                pay.pay(forged, target)
                st.error("Payment went through. This should never happen.")
            except PermissionError as exc:
                st.success(f"pay() refused: {exc}")


def sidebar() -> None:
    st.sidebar.title("🤝 HAND")
    st.sidebar.markdown("**Human Autonomous Nonprofit Donation**")
    st.sidebar.caption(
        "Agents can ask and agents can give, but nothing is paid until the charity is "
        "verified and the giver's own rules are met."
    )
    st.sidebar.subheader("Settings")
    for name, default in [
        ("LLM_MODE", "mock"),
        ("LIVE_SEARCH", "off"),
        ("STORE", "json"),
        ("PROSPECT_ENGINE", "rules"),
    ]:
        st.sidebar.markdown(f"`{name}` = `{os.environ.get(name, default)}`")
    st.sidebar.caption(
        "Sponsor tools: MongoDB Atlas (STORE=mongo), You.com web warnings "
        "(LIVE_SEARCH=on), cognee graph (PROSPECT_ENGINE=cognee). Each falls back offline."
    )
    st.sidebar.caption("No real payments: pay() writes mock receipts to out/receipts/.")


def main() -> None:
    st.set_page_config(page_title="HAND", page_icon="🤝", layout="wide")
    sidebar()
    if not os.environ.get("GATE_SECRET"):
        st.error(
            "GATE_SECRET is not set. Run `cp .env.example .env`, then "
            "`uv run --env-file .env streamlit run app.py`."
        )
        st.stop()

    donors, nonprofits = load("donors"), load("nonprofits")
    prospects, registry = load("prospects"), load("registry")

    tab_np, tab_giver, tab_ledger = st.tabs(["Nonprofit", "Giver", "Ledger"])
    with tab_np:
        nonprofit_tab(nonprofits, prospects)
    with tab_giver:
        giver_tab(donors, nonprofits, registry)
    with tab_ledger:
        ledger_tab(nonprofits)


main()
