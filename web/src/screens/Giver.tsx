// Giver area (design board "3 · Giver"): Run my agent, inbox, suggestions, mandate, spend.
import { useEffect, useState } from "react";
import { api, type GiverView, type InboxItem, type Mandate, type Nonprofit } from "../api";
import { Icon, type IconName } from "../icons";
import { href } from "../route";
import {
  Badge,
  CheckCard,
  LoadError,
  Loading,
  TagBadge,
  causeLabel,
  money,
  sentence,
  useAction,
  useLoad,
  useToast,
  utcTime,
} from "../ui";

const GREEN = "#1D7344";
const AMBER = "#9A5D00";
const RED = "#B4261B";
const GREY = "#62646A";

/** Policy reasons use raw cause ids ("disaster_relief"); show them as words. */
const readable = (text: string) => sentence(text.replace(/\b[a-z]+(?:_[a-z]+)+\b/g, (m) => m.replace(/_/g, " ")));

function reasonIcon(text: string): [IconName, string] {
  if (/open to/.test(text)) return ["plus", AMBER];
  if (/over your|at or above|only \$/.test(text)) return ["warning", AMBER];
  return ["check", GREEN];
}

function Reason({ text, icon, colour }: { text: string; icon?: IconName; colour?: string }) {
  const [name, c] = icon ? [icon, colour ?? GREY] : reasonIcon(text);
  return (
    <div className="reason">
      <Icon name={name} size={16} strokeWidth={2} style={{ color: c }} />
      {readable(text)}
    </div>
  );
}

function greeting(): string {
  const hour = new Date().getHours();
  return hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
}

export function GiverScreen({ id }: { id: string }) {
  const { data, error, reload } = useLoad(() => api.giver(id), [id]);
  const nonprofits = useLoad(() => api.nonprofits(), []);
  const { busy, run } = useAction();
  const toast = useToast();

  if (error) return <LoadError error={error} />;
  if (!data) return <Loading />;

  const { inbox, mandate, spend } = data;
  const first = data.giver.name.split(" ")[0];
  const need = inbox.needs_you.length;
  const autonomousPaid = inbox.paid.filter((i) => i.autonomous).length;

  const approve = (item: InboxItem) =>
    run(`approve-${item.ask_id}`, () => api.approve(id, item.ask_id), (r) => {
      toast("success", r.message);
      reload();
    });

  return (
    <main className="page">
      <div className="row-between" style={{ flexWrap: "wrap", alignItems: "flex-end", gap: "16px 24px" }}>
        <div className="stack">
          <h1 style={{ fontSize: 40, lineHeight: 1.1 }}>
            {greeting()}, {first}
          </h1>
          <p style={{ margin: 0, fontSize: 17, color: "#33353B" }}>
            <strong>
              {need === 0 ? "Nothing needs you" : `${need} ${need === 1 ? "ask needs" : "asks need"} you`}
            </strong>{" "}
            · your agent has paid {autonomousPaid} on its own
          </p>
        </div>
        <div className="row legend">
          <Badge tone="agent" icon="robot">
            Agent
          </Badge>{" "}
          did it alone
          <Badge tone="human" icon="person">
            You
          </Badge>{" "}
          approved it
        </div>
      </div>

      <div className="columns">
        <div className="col-main">
          <RunAgent
            view={data}
            busy={busy === "run"}
            onRun={() => run("run", () => api.runAgent(id), reload)}
          />

          <section aria-labelledby="inbox-h" className="stack" style={{ gap: 22 }}>
            <h2 id="inbox-h" style={{ fontSize: 26 }}>
              Inbox
            </h2>

            <Group title="Needs you" count={need} tone="solid-amber">
              {need === 0 ? (
                <div className="empty fadein">
                  <span className="empty-icon" aria-hidden="true">
                    <Icon name="check" size={20} strokeWidth={2.2} />
                  </span>
                  <div className="stack" style={{ gap: 2 }}>
                    <span style={{ fontSize: 17, fontWeight: 700 }}>Nothing needs you right now</span>
                    <span className="hint">
                      Your agent will ask when something falls outside what it may do alone.
                    </span>
                  </div>
                </div>
              ) : (
                inbox.needs_you.map((item) => (
                  <HoldCard
                    key={item.ask_id}
                    item={item}
                    busy={busy === `approve-${item.ask_id}`}
                    onApprove={() => approve(item)}
                  />
                ))
              )}
            </Group>

            <Group title="Paid" count={inbox.paid.length} tone="solid-green">
              {inbox.paid.length === 0 && <p className="hint">Nothing paid yet this session.</p>}
              {inbox.paid.map((item) =>
                item.autonomous ? (
                  <AutonomousCard key={item.ask_id} item={item} />
                ) : (
                  <ApprovedRow key={item.ask_id} item={item} />
                ),
              )}
            </Group>

            <Group title="Blocked" count={inbox.blocked.length} tone="solid-red">
              {inbox.blocked.length === 0 && <p className="hint">Nothing blocked.</p>}
              {inbox.blocked.map((item) => (
                <BlockedCard key={item.ask_id} item={item} />
              ))}
            </Group>

            <div className="dashed-row">
              <span className="row" style={{ gap: 10 }}>
                <Icon name="eyeOff" size={18} />
                <span>
                  <strong>Quiet declines: {inbox.declined}</strong> (outside your mandate, not shown)
                </span>
              </span>
              <a href={href({ area: "ledger" })} style={{ fontSize: 14, fontWeight: 600 }}>
                See them in the ledger
              </a>
            </div>
          </section>

          <Suggestions
            view={data}
            busy={busy}
            onConfirm={(nid) =>
              run(`confirm-${nid}`, () => api.confirm(id, nid), (r) => {
                toast("success", r.message);
                reload();
              })
            }
          />

          <DemoAsk
            nonprofits={nonprofits.data ?? []}
            busy={busy === "demo"}
            onSend={(nid) =>
              run("demo", () => api.demoAsk(id, nid), (r) => {
                const kinds = { paid: "success", needs_you: "warning", blocked: "error", declined: "info" } as const;
                toast(kinds[r.kind], r.message);
                reload();
              })
            }
          />
        </div>

        <aside className="col-side">
          <MandateCard
            key={id}
            mandate={mandate}
            causes={data.causes}
            nearMissLimit={spend.near_miss_limit}
            onSave={(changes) =>
              run("mandate", () => api.editMandate(id, changes), () => {
                toast("success", "Mandate saved for this session.");
                reload();
              })
            }
            saving={busy === "mandate"}
          />
          <SpendCard view={data} />
        </aside>
      </div>
    </main>
  );
}

function Group({
  title,
  count,
  tone,
  children,
}: {
  title: string;
  count: number;
  tone: "solid-amber" | "solid-green" | "solid-red";
  children: React.ReactNode;
}) {
  return (
    <div className="stack" style={{ gap: 12 }}>
      <div className="row" style={{ gap: 10 }}>
        <h3 style={{ fontSize: 18 }}>{title}</h3>
        <span className={`b b-${tone} num`}>{count}</span>
      </div>
      {children}
    </div>
  );
}

function ItemHead({ item, children }: { item: InboxItem; children: React.ReactNode }) {
  return (
    <div className="item-head">
      <span className="item-name">{item.nonprofit.name}</span>
      <span className="item-amount num">{money(item.amount)}</span>
      <span className="item-campaign">{item.nonprofit.campaign}</span>
      <span className="spacer" />
      {children}
    </div>
  );
}

function HoldCard({ item, busy, onApprove }: { item: InboxItem; busy: boolean; onApprove: () => void }) {
  return (
    <article className="card item item-hold fadein">
      <ItemHead item={item}>
        {item.tags.map((t) => (
          <TagBadge key={t} tag={t} />
        ))}
        {item.check.decision === "ask" && (
          <Badge tone="amber" icon="question">
            Check says ask
          </Badge>
        )}
      </ItemHead>
      <div className="item-body">
        <div className="item-why">
          <span className="lbl">Why it's here</span>
          {item.reasons.map((r) => (
            <Reason key={r} text={r} />
          ))}
          {item.check.decision === "ask" && (
            <Reason text="The charity check wants a person to look before money moves" icon="question" colour={AMBER} />
          )}
          <div className="mono gate-line">Gate: hold · signed {item.token}</div>
        </div>
        <CheckCard check={item.check} />
      </div>
      <div className="item-actions">
        <button
          type="button"
          className="btn btn-primary"
          style={{ minHeight: 50, padding: "0 22px", fontSize: 16 }}
          onClick={onApprove}
          disabled={busy}
        >
          <Icon name="check" strokeWidth={2} />
          Approve and pay {money(item.amount)}
        </button>
        <span className="hint">The gate signs a new allow with your name on it; then the payment runs.</span>
      </div>
    </article>
  );
}

function AutonomousCard({ item }: { item: InboxItem }) {
  return (
    <article className="card item fadein">
      <ItemHead item={item}>
        <Badge tone="solid-agent" icon="robot">
          Autonomous
        </Badge>
        <PaidBadge item={item} />
      </ItemHead>
      <div className="item-body">
        <div className="item-why">
          <span className="lbl">Why your agent paid it</span>
          {item.reasons.map((r) => (
            <Reason key={r} text={r} />
          ))}
          <div className="mono gate-line">
            Gate: allow · signed {item.token}
            {item.paid_at && ` · paid ${utcTime(item.paid_at, true)}`}
          </div>
        </div>
        <CheckCard check={item.check} />
      </div>
    </article>
  );
}

function ApprovedRow({ item }: { item: InboxItem }) {
  return (
    <article className="card compact fadein">
      <span style={{ fontSize: 17, fontWeight: 700 }}>{item.nonprofit.name}</span>
      <span className="num" style={{ font: "700 17px 'Space Grotesk', sans-serif" }}>
        {money(item.amount)}
      </span>
      <span className="item-campaign">{item.nonprofit.campaign}</span>
      <span className="spacer" />
      {item.approved && (
        <Badge tone="human" icon="person">
          Approved by you
        </Badge>
      )}
      <PaidBadge item={item} />
      <span className="hint" style={{ flex: "1 1 100%" }}>
        Check: {item.check.decision} {item.check.score}/100
        {item.paid_at && ` · paid ${utcTime(item.paid_at)}`}
      </span>
    </article>
  );
}

function PaidBadge({ item }: { item: InboxItem }) {
  return item.paid ? (
    <Badge tone="green" icon="check">
      Paid
    </Badge>
  ) : (
    <Badge tone="amber" icon="clock">
      Payment pending
    </Badge>
  );
}

function BlockedCard({ item }: { item: InboxItem }) {
  return (
    <article className="card item item-block fadein">
      <ItemHead item={item}>
        <Badge tone="solid-red" icon="x">
          Blocked
        </Badge>
      </ItemHead>
      <div className="item-body">
        <div className="item-why" style={{ flex: "1 1 260px" }}>
          <span className="lbl">Why it was refused</span>
          <Reason
            text="The charity check says block, so the gate refused. No money can move."
            icon="x"
            colour={RED}
          />
          {item.reasons.length > 0 && (
            <span className="lbl" style={{ marginTop: 4 }}>
              Your mandate alone would have said
            </span>
          )}
          {item.reasons.map((r) => (
            <div key={r} className="reason" style={{ color: "#4A4D55" }}>
              <Icon name="info" size={16} style={{ color: GREY }} />
              {readable(r)}
            </div>
          ))}
          <div className="mono gate-line">Gate: block · signed {item.token}</div>
        </div>
        <div style={{ flex: "1 1 380px", display: "flex" }}>
          <CheckCard check={item.check} />
        </div>
      </div>
    </article>
  );
}

function RunAgent({ view, busy, onRun }: { view: GiverView; busy: boolean; onRun: () => void }) {
  const last = view.last_run;
  const never = view.mandate.autonomous_pct === 0;
  return (
    <section aria-label="Run my agent" className="run-agent">
      <button
        type="button"
        className="btn btn-agent"
        style={{ minHeight: 56, padding: "0 26px", fontSize: 17, borderRadius: 12 }}
        onClick={onRun}
        disabled={busy}
      >
        <Icon name="play" />
        {busy ? "Running…" : "Run my agent"}
      </button>
      <div className="stack" style={{ flex: "1 1 360px", gap: 6 }}>
        {last ? (
          <>
            <div style={{ fontSize: 18, fontWeight: 700, color: "#26236E" }}>
              Checked {last.suggested} {last.suggested === 1 ? "suggestion" : "suggestions"}: paid{" "}
              {last.paid.length}, queued {last.queued} for you
            </div>
            <div className="row" style={{ fontSize: 14, color: "#33306F" }}>
              {last.paid.map((p) => (
                <span key={p.name}>
                  Paid {p.name} {money(p.amount)}
                </span>
              ))}
              {last.blocked > 0 && <span>{last.blocked} refused by the gate</span>}
              {last.already_waiting > 0 && <span>{last.already_waiting} already waiting for you</span>}
              <span className="mono" style={{ fontSize: 13 }}>
                {utcTime(last.at)}
              </span>
            </div>
          </>
        ) : (
          <>
            <div style={{ fontSize: 18, fontWeight: 700, color: "#26236E" }}>
              Your agent finds verified charities that fit your mandate
            </div>
            <div style={{ fontSize: 14, color: "#33306F" }}>
              {never
                ? "Your autonomous share is 0%, so it pays nothing alone: everything it finds waits for you."
                : `It pays alone only inside your autonomous pot and under ${money(view.mandate.auto_approve_under)} a gift. Everything else waits for you.`}
            </div>
          </>
        )}
      </div>
    </section>
  );
}

function Suggestions({
  view,
  busy,
  onConfirm,
}: {
  view: GiverView;
  busy: string | null;
  onConfirm: (nonprofitId: string) => void;
}) {
  return (
    <section aria-labelledby="sugg-h" className="stack" style={{ gap: 14 }}>
      <div className="row-between" style={{ alignItems: "baseline" }}>
        <h2 id="sugg-h" style={{ fontSize: 24 }}>
          Suggestions
        </h2>
        <span className="hint">Proposed by your agent. Nothing is paid until you confirm.</span>
      </div>
      {view.suggestions.length === 0 ? (
        <p className="hint">No new charities fit your mandate right now.</p>
      ) : (
        <div className="cards-grid">
          {view.suggestions.map((s) => (
            <article key={s.nonprofit_id} className="card" style={{ padding: "18px 20px" }}>
              <div className="stack" style={{ gap: 12 }}>
                <div className="row-between" style={{ alignItems: "flex-start" }}>
                  <div className="stack" style={{ gap: 4 }}>
                    <span style={{ fontSize: 17, fontWeight: 700 }}>{s.nonprofit.name}</span>
                    <span className="hint">
                      {causeLabel(s.nonprofit.cause)} · {s.nonprofit.campaign}
                    </span>
                  </div>
                  <span className="num" style={{ font: "700 22px/1 'Space Grotesk', sans-serif" }}>
                    {money(s.amount)}
                  </span>
                </div>
                <p style={{ margin: 0, fontSize: 15, lineHeight: 1.45, color: "#33353B" }}>
                  <strong>Why:</strong> {readable(s.why)}.
                </p>
                {s.proofs > 0 && (
                  <span className="hint">
                    {s.proofs} proof{s.proofs > 1 ? "s" : ""} supplied by the nonprofit, not verified by the
                    platform
                  </span>
                )}
                <div className="row">
                  <button
                    type="button"
                    className="btn btn-sm btn-primary"
                    onClick={() => onConfirm(s.nonprofit_id)}
                    disabled={busy === `confirm-${s.nonprofit_id}`}
                  >
                    Confirm {money(s.amount)}
                  </button>
                  {s.waiting && (
                    <Badge tone="amber" icon="clock">
                      Waiting in your inbox
                    </Badge>
                  )}
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}

function DemoAsk({
  nonprofits,
  busy,
  onSend,
}: {
  nonprofits: Nonprofit[];
  busy: boolean;
  onSend: (nonprofitId: string) => void;
}) {
  const [nid, setNid] = useState("");
  const chosen = nonprofits.find((n) => n.id === nid) ?? nonprofits[0];
  return (
    <section aria-labelledby="demo-h" className="demo-box">
      <div className="stack" style={{ gap: 4 }}>
        <span className="lbl">Demo</span>
        <h3 id="demo-h" style={{ fontSize: 18 }}>
          Incoming ask
        </h3>
        <span className="hint">
          Send any nonprofit's ask to this giver through the gate, including ones the platform would never
          route here.
        </span>
      </div>
      <div className="row" style={{ gap: 10 }}>
        <select
          className="select"
          aria-label="From nonprofit"
          value={chosen?.id ?? ""}
          onChange={(e) => setNid(e.target.value)}
        >
          {nonprofits.map((n) => (
            <option key={n.id} value={n.id}>
              {n.name} · {money(n.ask_amount)} · {causeLabel(n.cause)}
            </option>
          ))}
        </select>
        <button
          type="button"
          className="btn btn-secondary"
          disabled={!chosen || busy}
          onClick={() => chosen && onSend(chosen.id)}
        >
          <Icon name="send" />
          Send ask through the gate
        </button>
      </div>
    </section>
  );
}

function MandateCard({
  mandate,
  causes,
  nearMissLimit,
  onSave,
  saving,
}: {
  mandate: Mandate;
  causes: string[];
  nearMissLimit: number;
  onSave: (changes: Partial<Mandate>) => void;
  saving: boolean;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(mandate);
  useEffect(() => setDraft(mandate), [mandate]);
  const pot = (mandate.annual_budget * mandate.autonomous_pct) / 100;

  return (
    <section aria-labelledby="mandate-h" className="card" style={{ padding: 22 }}>
      <div className="stack" style={{ gap: 18 }}>
        <div className="row-between">
          <h2 id="mandate-h" style={{ fontSize: 22 }}>
            My mandate
          </h2>
          {!editing && (
            <button type="button" className="btn btn-sm btn-secondary" onClick={() => setEditing(true)}>
              <Icon name="pencil" />
              Edit
            </button>
          )}
        </div>
        <div className="privacy-strip">
          <Icon name="lock" size={18} />
          Your mandate is never shown to nonprofits
        </div>

        {!editing ? (
          <dl className="fadein" style={{ margin: 0, display: "flex", flexDirection: "column" }}>
            <div className="dl-row">
              <dt className="lbl">I give to</dt>
              <dd className="row" style={{ gap: 6 }}>
                {mandate.causes.length === 0 && <span className="hint">No causes yet</span>}
                {mandate.causes.map((c) => (
                  <span key={c} className="chip" style={{ padding: "0 12px" }}>
                    {causeLabel(c)}
                  </span>
                ))}
              </dd>
            </div>
            <div className="dl-row">
              <dt className="lbl">Open to</dt>
              <dd className="row" style={{ gap: 6 }}>
                {mandate.open_to_causes.length === 0 && <span className="hint">Nothing else</span>}
                {mandate.open_to_causes.map((c) => (
                  <span key={c} className="chip chip-open" style={{ padding: "0 12px" }}>
                    {causeLabel(c)}
                  </span>
                ))}
              </dd>
            </div>
            <div className="dl-row" style={{ gap: 4 }}>
              <dt className="lbl">Budget and cap</dt>
              <dd className="num">
                <strong>{money(mandate.annual_budget)}</strong> a year, <strong>{money(mandate.max_per_gift)}</strong>{" "}
                per gift. Asks up to {money(nearMissLimit)} still reach you.
              </dd>
            </div>
            <div className="dl-row" style={{ gap: 4 }}>
              <dt className="lbl" style={{ color: "#3B36A8" }}>
                Agent may give alone
              </dt>
              <dd className="num">
                {mandate.autonomous_pct === 0 ? (
                  "Never. Every gift waits for you."
                ) : (
                  <>
                    Up to <strong>{money(pot)}</strong> this year ({mandate.autonomous_pct}%), only gifts under{" "}
                    <strong>{money(mandate.auto_approve_under)}</strong>.
                  </>
                )}
              </dd>
            </div>
            <div className="dl-row" style={{ gap: 4, paddingBottom: 0 }}>
              <dt className="lbl">Found by nonprofits</dt>
              <dd>{mandate.match_opt_in ? "Yes, anonymously" : "No"}</dd>
            </div>
          </dl>
        ) : (
          <form
            className="fadein stack"
            style={{ gap: 20 }}
            onSubmit={(e) => {
              e.preventDefault();
              onSave(draft);
              setEditing(false);
            }}
          >
            <CauseField
              label="Causes I give to"
              value={draft.causes}
              taken={draft.open_to_causes}
              all={causes}
              open={false}
              onChange={(v) => setDraft({ ...draft, causes: v })}
            />
            <CauseField
              label="Open to"
              value={draft.open_to_causes}
              taken={draft.causes}
              all={causes}
              open
              onChange={(v) => setDraft({ ...draft, open_to_causes: v })}
              hint='Shown to you as "new interest". Never paid without you.'
            />
            <div className="grid-2">
              <NumberField label="Yearly budget" prefix="$" value={draft.annual_budget} onChange={(v) => setDraft({ ...draft, annual_budget: v })} />
              <NumberField label="Cap per gift" prefix="$" value={draft.max_per_gift} onChange={(v) => setDraft({ ...draft, max_per_gift: v })} />
            </div>
            <NumberField
              label="Near-miss"
              suffix="%"
              max={100}
              value={draft.near_miss_pct}
              onChange={(v) => setDraft({ ...draft, near_miss_pct: v })}
              hint={`Asks up to ${money(draft.max_per_gift * (1 + draft.near_miss_pct / 100))} are still shown to you, tagged "slightly over".`}
              narrow
            />
            <div className="grid-2 agent-box">
              <NumberField
                label="Autonomous share"
                suffix="%"
                max={100}
                value={draft.autonomous_pct}
                onChange={(v) => setDraft({ ...draft, autonomous_pct: v })}
                hint={`Pot: ${money((draft.annual_budget * draft.autonomous_pct) / 100)}`}
              />
              <NumberField
                label="Per-gift ceiling"
                prefix="$"
                value={draft.auto_approve_under}
                onChange={(v) => setDraft({ ...draft, auto_approve_under: v })}
                hint="Pays alone only below this"
              />
            </div>
            <div className="row" style={{ alignItems: "flex-start", gap: 14, flexWrap: "nowrap" }}>
              <button
                type="button"
                role="switch"
                aria-checked={draft.match_opt_in}
                aria-labelledby="find-me"
                className="toggle press"
                onClick={() => setDraft({ ...draft, match_opt_in: !draft.match_opt_in })}
              >
                <span />
              </button>
              <div className="stack" style={{ gap: 4 }}>
                <span id="find-me" style={{ fontSize: 15, fontWeight: 600 }}>
                  Let interested nonprofits find me (anonymously)
                </span>
                <span className="hint">
                  They see a handle like giver-3fa91c0e and why you match. Never your name or numbers.
                </span>
              </div>
            </div>
            <div className="row">
              <button type="submit" className="btn btn-primary" disabled={saving}>
                Save mandate
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => {
                  setDraft(mandate);
                  setEditing(false);
                }}
              >
                Cancel
              </button>
            </div>
            <span className="hint">Edits last while the server runs. Nothing is written to the data files.</span>
          </form>
        )}
      </div>
    </section>
  );
}

export function CauseField({
  label,
  value,
  taken,
  all,
  open,
  onChange,
  hint,
}: {
  label: string;
  value: string[];
  taken: string[];
  all: string[];
  open: boolean;
  onChange: (causes: string[]) => void;
  hint?: string;
}) {
  const left = all.filter((c) => !value.includes(c) && !taken.includes(c));
  return (
    <div className="field">
      <label>{label}</label>
      <div className="chips-box">
        {value.map((c) => (
          <span key={c} className={`chip ${open ? "chip-open" : ""}`}>
            {causeLabel(c)}
            <button type="button" aria-label={`Remove ${causeLabel(c)}`} onClick={() => onChange(value.filter((x) => x !== c))}>
              <Icon name="x" size={12} strokeWidth={2.4} />
            </button>
          </span>
        ))}
        {left.length > 0 && (
          <select
            aria-label={`Add to ${label}`}
            value=""
            onChange={(e) => e.target.value && onChange([...value, e.target.value])}
          >
            <option value="">Add a cause</option>
            {left.map((c) => (
              <option key={c} value={c}>
                {causeLabel(c)}
              </option>
            ))}
          </select>
        )}
      </div>
      {hint && <span className="hint">{hint}</span>}
    </div>
  );
}

export function NumberField({
  label,
  value,
  onChange,
  prefix,
  suffix,
  max,
  hint,
  narrow,
  step,
  blankZero,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
  prefix?: string;
  suffix?: string;
  max?: number;
  hint?: string;
  narrow?: boolean;
  step?: number;
  blankZero?: boolean;
}) {
  const fieldId = `f-${label.replace(/\W+/g, "-").toLowerCase()}`;
  return (
    <div className="field">
      <label htmlFor={fieldId}>{label}</label>
      <div className="inp" style={narrow ? { maxWidth: 160 } : undefined}>
        {prefix && <span>{prefix}</span>}
        <input
          id={fieldId}
          type="number"
          min={0}
          max={max}
          step={step ?? (suffix === "%" ? 1 : 500)}
          value={blankZero && value === 0 ? "" : value}
          onFocus={(e) => e.target.select()}
          onChange={(e) => onChange(Math.max(0, Math.min(max ?? Infinity, Number(e.target.value) || 0)))}
        />
        {suffix && <span>{suffix}</span>}
      </div>
      {hint && <span className="hint">{hint}</span>}
    </div>
  );
}

function SpendCard({ view }: { view: GiverView }) {
  const { spend, mandate } = view;
  const usedPct = spend.pot > 0 ? Math.min(100, (spend.autonomous_spent / spend.pot) * 100) : 0;
  return (
    <section aria-label="Spend summary" className="card" style={{ padding: 22 }}>
      <div className="stack" style={{ gap: 18 }}>
        <div className="stack" style={{ gap: 4 }}>
          <span className="lbl">Spent this year</span>
          <span className="num" style={{ font: "700 32px/1.05 'Space Grotesk', sans-serif" }}>
            {money(spend.spent)}
          </span>
          <span className="hint">of {money(spend.budget)} budget</span>
        </div>
        <div className="stack" style={{ paddingTop: 16, borderTop: "1px solid #ECEAE3" }}>
          <div className="row-between" style={{ alignItems: "baseline" }}>
            <span className="lbl" style={{ color: "#3B36A8" }}>
              Autonomous pot
            </span>
            <span className="num" style={{ fontSize: 15 }}>
              <strong style={{ font: "700 22px 'Space Grotesk', sans-serif", color: "#3B36A8" }}>
                {money(spend.autonomous_spent)}
              </strong>{" "}
              of {money(spend.pot)}
            </span>
          </div>
          <div
            className="meter"
            role="progressbar"
            aria-label="Autonomous pot used"
            aria-valuemin={0}
            aria-valuemax={spend.pot}
            aria-valuenow={spend.autonomous_spent}
            style={{ height: 14 }}
          >
            <span style={{ width: `${usedPct}%`, background: "#3B36A8" }} />
          </div>
          <div className="stack" style={{ gap: 6, fontSize: 13, color: "#45474D" }}>
            <span className="row" style={{ gap: 8 }}>
              <span className="swatch" style={{ background: "#3B36A8" }} />
              Paid by your agent this year · {money(spend.autonomous_spent)}
            </span>
            <span className="row" style={{ gap: 8 }}>
              <span className="swatch" style={{ background: "#ECEBE6", border: "1px solid #CFCDC4" }} />
              <strong>{money(spend.autonomous_left)} left</strong> for gifts under {money(mandate.auto_approve_under)}
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}
