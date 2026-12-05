// Sign up as a nonprofit or a giver. There is still no authentication: a sign-up creates
// an account the demo can switch to. A new nonprofit gets no head start: the charity check
// runs on it like on any other, so it is verified only if its EIN and name match the registry.
// Stage S5: once the EIN is found in the registry, "Fill from the web" suggests the public
// details from web pages about the registered name. Suggestions fill only empty fields, each
// shows its source, and none is ever verified: the person reviews them before submitting.
import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  api,
  type Check,
  type GiverSignUp,
  type Nonprofit,
  type NonprofitSignUp,
  type RegistryEntry,
  type WebDetailField,
  type WebDetails,
  type WebSource,
} from "../api";
import { Icon, Logo } from "../icons";
import { href } from "../route";
import { Badge, CheckCard, causeLabel, money, useAction, useToast } from "../ui";
import { CauseField, NumberField } from "./Giver";

const PAYMENT_METHODS: [string, string][] = [
  ["card", "Card"],
  ["ach", "Bank transfer (ACH)"],
  ["check", "Check"],
  ["wire", "Wire only"],
  ["gift_card", "Gift cards only"],
  ["crypto", "Crypto only"],
];
const EIN = /^\d{2}-\d{7}$/;

export function SignUp({ role, onCreated }: { role: "nonprofit" | "giver"; onCreated: () => Promise<void> }) {
  const np = role === "nonprofit";
  return (
    <div className="signup">
      <header className="row-between" style={{ maxWidth: 760, width: "100%" }}>
        <a href={href({ area: "home" })} className="row" style={{ gap: 10, color: "#17191E", textDecoration: "none" }}>
          <Logo size={28} />
          <span style={{ font: "700 22px/1 'Space Grotesk', Inter, sans-serif" }}>Hang</span>
        </a>
        <a href={href({ area: "home" })} className="btn btn-sm btn-secondary">
          Back to sign in
        </a>
      </header>
      <div className="card signup-card fadein" key={role}>
        <div className="stack" style={{ gap: 8 }}>
          <span className="lbl">{np ? "New nonprofit" : "New giver"}</span>
          <h1 style={{ fontSize: 34 }}>{np ? "Sign up as a nonprofit" : "Sign up as a giver"}</h1>
          <p style={{ margin: 0, fontSize: 15, color: "#4A4D55" }}>
            {np
              ? "Giver agents check you against the charity registry before any money moves. Only what matches the registry is marked verified."
              : "Set your private rules. Your agent gives small amounts inside them on its own and asks you about everything else."}
          </p>
        </div>
        {np ? <NonprofitForm onCreated={onCreated} /> : <GiverForm onCreated={onCreated} />}
      </div>
    </div>
  );
}

// --- nonprofit -----------------------------------------------------------------------------

const EMPTY_NONPROFIT: NonprofitSignUp = {
  name: "",
  ein: "",
  cause: "",
  mission: "",
  campaign: "",
  ask_amount: 0,
  domain: "",
  payment_account_name: "",
  payment_method: "card",
  year_founded: null,
  location: "",
  programs: "",
  contact: "",
  about: "",
};

// Web suggestions go only into empty fields; a value already typed is never replaced.
function mergeWebDetails(form: NonprofitSignUp, found: WebDetails) {
  const next = { ...form };
  const filled: Partial<Record<WebDetailField, WebSource>> = {};
  for (const [key, src] of Object.entries(found.fields) as [WebDetailField, WebSource][]) {
    if (key === "year_founded") {
      if (next.year_founded) continue;
      next.year_founded = Number(src.value);
    } else {
      if (next[key].trim()) continue;
      next[key] = src.value;
    }
    filled[key] = src;
  }
  return { next, filled };
}

type Lookup =
  | { state: "idle" }
  | { state: "looking" }
  | { state: "found"; entry: RegistryEntry }
  | { state: "missing" };

function NonprofitForm({ onCreated }: { onCreated: () => Promise<void> }) {
  const toast = useToast();
  const { busy, run } = useAction();
  const [form, setForm] = useState(EMPTY_NONPROFIT);
  const formRef = useRef(form);
  formRef.current = form;
  const [causes, setCauses] = useState<string[]>([]);
  const [lookup, setLookup] = useState<Lookup>({ state: "idle" });
  const [created, setCreated] = useState<{ nonprofit: Nonprofit; check: Check } | null>(null);
  const [liveSearch, setLiveSearch] = useState(false);
  const [web, setWeb] = useState<{ sources: Partial<Record<WebDetailField, WebSource>>; note: string } | null>(null);
  const set = <K extends keyof NonprofitSignUp>(key: K, value: NonprofitSignUp[K]) => setForm((f) => ({ ...f, [key]: value }));

  useEffect(() => {
    api.causes().then(setCauses, () => {});
    api.settings().then(
      (s) => setLiveSearch(s.live_search.trim().toLowerCase() === "on"),
      () => {},
    );
  }, []);

  // Suggestions belong to one EIN: a new EIN clears their source notes.
  useEffect(() => setWeb(null), [form.ein]);

  const fillFromWeb = (entry: RegistryEntry) =>
    run("web", () => api.webDetails(entry.ein), (found: WebDetails) => {
      // Decided on the form as it is now, so the note and the fields agree.
      const { next, filled } = mergeWebDetails(formRef.current, found);
      setForm(next);
      const count = Object.keys(filled).length;
      const note =
        count > 0
          ? `Filled ${count} empty field${count === 1 ? "" : "s"} from ${found.searched} web page${found.searched === 1 ? "" : "s"}. Check each one before you submit.`
          : found.searched === 0
            ? "The web search found no pages about this charity."
            : !found.llm_live
              ? "Pages were found, but LLM_MODE=mock reads nothing from them. Set LLM_MODE=live."
              : Object.keys(found.fields).length > 0
                ? "Everything found is already filled in. Nothing was changed."
                : "Nothing usable was found on the web.";
      setWeb({ sources: filled, note });
    });

  // Look the EIN up as soon as it is complete.
  useEffect(() => {
    if (!EIN.test(form.ein)) {
      setLookup({ state: "idle" });
      return;
    }
    let live = true;
    setLookup({ state: "looking" });
    api.registry(form.ein).then(
      (entry) => live && setLookup({ state: "found", entry }),
      () => live && setLookup({ state: "missing" }),
    );
    return () => {
      live = false;
    };
  }, [form.ein]);

  const useRegistered = (entry: RegistryEntry) =>
    setForm((f) => ({
      ...f,
      name: entry.legal_name,
      payment_account_name: f.payment_account_name || entry.legal_name,
    }));

  if (created) {
    const { nonprofit, check } = created;
    return (
      <div className="stack fadein" style={{ gap: 18 }}>
        <div className="row" style={{ gap: 10 }}>
          <Badge tone="green" icon="check">
            Account created
          </Badge>
          <span className="mono hint">{nonprofit.id}</span>
        </div>
        <p style={{ margin: 0, fontSize: 16 }}>
          <strong>{nonprofit.name}</strong> is on Hang. This is what every giver agent sees first:
        </p>
        <CheckCard check={check} />
        <p className="hint" style={{ margin: 0 }}>
          {check.decision === "allow"
            ? "Giver agents can now suggest you and pay you inside their givers' rules."
            : check.decision === "block"
              ? "No giver agent will pay you while the check says block. Nothing is hidden: the findings above are what they see."
              : "Giver agents will ask their giver before paying you."}
        </p>
        <div className="row">
          <a href={href({ area: "nonprofit", id: nonprofit.id, page: "profile" })} className="btn btn-primary">
            Open my profile
            <Icon name="chevronRight" />
          </a>
          <a href={href({ area: "nonprofit", id: nonprofit.id, page: "outreach" })} className="btn btn-secondary">
            Find givers
          </a>
        </div>
      </div>
    );
  }

  // What still blocks the submit button, in form order, so a disabled button says why.
  const missing = [
    !EIN.test(form.ein) && "EIN",
    form.name.trim().length < 2 && "legal name",
    !form.domain.includes(".") && "website",
    !form.cause && "cause",
    form.mission.trim().length < 5 && "mission",
    form.campaign.trim().length < 3 && "campaign",
    !(form.ask_amount > 0) && "ask amount",
    form.payment_account_name.trim().length < 2 && "payment account name",
  ].filter((m): m is string => Boolean(m));
  const ready = missing.length === 0;

  return (
    <form
      noValidate
      className="stack"
      style={{ gap: 26 }}
      onSubmit={(e) => {
        e.preventDefault();
        run("signup", () => api.signUpNonprofit(form), async (result) => {
          await onCreated();
          setCreated(result);
          toast(result.check.decision === "allow" ? "success" : "warning", `Signed up ${result.nonprofit.name}.`);
        });
      }}
    >
      <Section title="Registration" note="Your EIN is how giver agents find you in the charity registry.">
        <TextField label="EIN" value={form.ein} onChange={(v) => set("ein", v.trim())} placeholder="12-3456789" mono narrow />
        <RegistryNote lookup={lookup} name={form.name} onUse={useRegistered} />
        {lookup.state === "found" && !lookup.entry.on_platform && (
          <WebFill
            liveSearch={liveSearch}
            busy={busy === "web"}
            disabled={busy !== null}
            note={web?.note}
            onFill={() => fillFromWeb(lookup.entry)}
          />
        )}
        <TextField
          label="Legal name"
          value={form.name}
          onChange={(v) => set("name", v)}
          hint="Must match the registry exactly to be verified."
        />
        <TextField label="Website" value={form.domain} onChange={(v) => set("domain", v.trim())} placeholder="example.org" prefix="https://" />
        <FromWeb src={web?.sources.domain} value={form.domain} />
      </Section>

      <Section title="Your ask" note="What givers and their agents read.">
        <div className="field">
          <label htmlFor="su-cause">Cause</label>
          <select id="su-cause" className="select" value={form.cause} onChange={(e) => set("cause", e.target.value)}>
            <option value="">Choose a cause</option>
            {causes.map((c) => (
              <option key={c} value={c}>
                {causeLabel(c)}
              </option>
            ))}
          </select>
        </div>
        <FromWeb src={web?.sources.cause} value={form.cause} />
        <TextField label="Mission" value={form.mission} onChange={(v) => set("mission", v)} />
        <FromWeb src={web?.sources.mission} value={form.mission} />
        <div className="grid-2">
          <TextField label="Campaign" value={form.campaign} onChange={(v) => set("campaign", v)} />
          <NumberField label="Ask amount" prefix="$" value={form.ask_amount} onChange={(v) => set("ask_amount", v)} step={100} blankZero />
        </div>
      </Section>

      <Section title="Payments" note="The check compares the account name with your registered name.">
        <div className="grid-2">
          <TextField label="Payment account name" value={form.payment_account_name} onChange={(v) => set("payment_account_name", v)} />
          <div className="field">
            <label htmlFor="su-method">Payment method</label>
            <select id="su-method" className="select" value={form.payment_method} onChange={(e) => set("payment_method", e.target.value)}>
              {PAYMENT_METHODS.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </div>
        </div>
        <span className="hint">All payments in this demo are mock receipts. No money moves.</span>
      </Section>

      <Section title="Public details" note="Optional. Each one fills a field of your receiver profile, marked public.">
        <div className="grid-2">
          <NumberField
            label="Year founded"
            value={form.year_founded ?? 0}
            onChange={(v) => set("year_founded", v || null)}
            max={2026}
            step={1}
            blankZero
          />
          <TextField label="Location" value={form.location} onChange={(v) => set("location", v)} placeholder="City, State" />
        </div>
        <FromWeb src={web?.sources.year_founded} value={String(form.year_founded ?? "")} />
        <FromWeb src={web?.sources.location} value={form.location} />
        <TextField label="Programs" value={form.programs} onChange={(v) => set("programs", v)} placeholder="Comma-separated" />
        <FromWeb src={web?.sources.programs} value={form.programs} />
        <TextField label="Contact" value={form.contact} onChange={(v) => set("contact", v)} placeholder="Website or email" />
        <FromWeb src={web?.sources.contact} value={form.contact} />
        <div className="field">
          <label htmlFor="su-about">About</label>
          <textarea id="su-about" rows={3} value={form.about} onChange={(e) => set("about", e.target.value)} />
          <span className="hint">Scanned like any page text. Text addressed to AI agents is refused.</span>
        </div>
        <FromWeb src={web?.sources.about} value={form.about} />
      </Section>

      <div className="stack" style={{ gap: 10 }}>
        <button
          type="submit"
          className="btn btn-primary"
          disabled={!ready || busy === "signup"}
          aria-busy={busy === "signup"}
        >
          {busy === "signup" ? "Running the charity check…" : "Create nonprofit account"}
        </button>
        {!ready && <span className="hint">Still needed: {missing.join(", ")}.</span>}
        <span className="hint">The charity check runs as soon as you submit. Your website's age can't be checked yet, so it counts as new.</span>
      </div>
    </form>
  );
}

function WebFill({
  liveSearch,
  busy,
  disabled,
  note,
  onFill,
}: {
  liveSearch: boolean;
  busy: boolean;
  disabled: boolean;
  note?: string;
  onFill: () => void;
}) {
  return (
    <div className="stack" style={{ gap: 6 }}>
      <div className="row" style={{ gap: 12 }}>
        <button
          type="button"
          className="btn btn-sm btn-secondary"
          disabled={!liveSearch || disabled}
          aria-busy={busy}
          onClick={onFill}
        >
          <Icon name="link" size={16} />
          {busy ? "Searching the web…" : "Fill from the web"}
        </button>
        <span className="hint">
          {liveSearch
            ? "Searches public pages about the registered name. Fills only empty fields, never your campaign, ask or payment details."
            : "Needs LIVE_SEARCH=on."}
        </span>
      </div>
      {note && (
        <span className="hint" role="status">
          {note}
        </span>
      )}
    </div>
  );
}

// Shown under a field while it still holds the value found on the web.
function FromWeb({ src, value }: { src?: WebSource; value: string }) {
  if (!src || value.trim() !== src.value) return null;
  let site = src.url;
  try {
    site = new URL(src.url).hostname.replace(/^www\./, "");
  } catch {
    // keep the raw url
  }
  return (
    <span className="hint" style={{ color: "#714400", marginTop: -8 }}>
      From the web, not verified: check this.{" "}
      <a href={src.url} target="_blank" rel="noreferrer noopener" title={src.title}>
        {site}
      </a>
    </span>
  );
}

function RegistryNote({ lookup, name, onUse }: { lookup: Lookup; name: string; onUse: (e: RegistryEntry) => void }) {
  if (lookup.state === "idle") return null;
  if (lookup.state === "looking") return <span className="hint">Looking up the registry…</span>;
  if (lookup.state === "missing")
    return (
      <div className="signup-note note-amber">
        <Icon name="warning" size={18} />
        <span>
          Not in the charity registry. You can still sign up, but the charity check will block you until you are
          registered.
        </span>
      </div>
    );
  const { entry } = lookup;
  if (entry.on_platform)
    return (
      <div className="signup-note note-red">
        <Icon name="x" size={18} />
        <span>
          <strong>{entry.legal_name}</strong> already has an account on Hang.
        </span>
      </div>
    );
  const matches = name.trim().toLowerCase() === entry.legal_name.toLowerCase();
  return (
    <div className="signup-note note-green">
      <Icon name="shield" size={18} />
      <span style={{ flex: "1 1 auto" }}>
        Found in the registry: <strong>{entry.legal_name}</strong> · {entry.status}
      </span>
      {!matches && (
        <button type="button" className="btn btn-sm btn-secondary" onClick={() => onUse(entry)}>
          Use this name
        </button>
      )}
    </div>
  );
}

// --- giver ---------------------------------------------------------------------------------

const START_MANDATE: GiverSignUp = {
  name: "",
  causes: [],
  open_to_causes: [],
  annual_budget: 100000,
  max_per_gift: 20000,
  near_miss_pct: 10,
  autonomous_pct: 10,
  auto_approve_under: 5000,
  match_opt_in: true,
};

function GiverForm({ onCreated }: { onCreated: () => Promise<void> }) {
  const toast = useToast();
  const { busy, run } = useAction();
  const [form, setForm] = useState(START_MANDATE);
  const [causes, setCauses] = useState<string[]>([]);
  useEffect(() => {
    api.causes().then(setCauses, () => {});
  }, []);
  const pot = (form.annual_budget * form.autonomous_pct) / 100;
  const ready = form.name.trim().length >= 2 && form.causes.length > 0 && form.annual_budget > 0 && form.max_per_gift > 0;

  return (
    <form
      noValidate
      className="stack"
      style={{ gap: 26 }}
      onSubmit={(e) => {
        e.preventDefault();
        run("signup", () => api.signUpGiver(form), async (giver) => {
          await onCreated();
          toast("success", `Welcome, ${giver.name}. Your agent is ready.`);
          window.location.hash = href({ area: "giver", id: giver.id });
        });
      }}
    >
      <Section title="You">
        <TextField
          label="Name"
          value={form.name}
          onChange={(v) => setForm({ ...form, name: v })}
          hint="Use an invented name: this demo holds no real people."
        />
      </Section>

      <Section title="Your mandate" note="Private. Nonprofits never see it.">
        <CauseField
          label="Causes I give to"
          value={form.causes}
          taken={form.open_to_causes}
          all={causes}
          open={false}
          onChange={(v) => setForm({ ...form, causes: v })}
        />
        <CauseField
          label="Open to"
          value={form.open_to_causes}
          taken={form.causes}
          all={causes}
          open
          onChange={(v) => setForm({ ...form, open_to_causes: v })}
          hint='Shown to you as "new interest". Never paid without you.'
        />
        <div className="grid-2">
          <NumberField label="Yearly budget" prefix="$" value={form.annual_budget} onChange={(v) => setForm({ ...form, annual_budget: v })} />
          <NumberField label="Cap per gift" prefix="$" value={form.max_per_gift} onChange={(v) => setForm({ ...form, max_per_gift: v })} />
        </div>
        <NumberField
          label="Near-miss"
          suffix="%"
          max={100}
          value={form.near_miss_pct}
          onChange={(v) => setForm({ ...form, near_miss_pct: v })}
          hint={`Asks up to ${money(form.max_per_gift * (1 + form.near_miss_pct / 100))} still reach you, tagged "slightly over".`}
          narrow
        />
      </Section>

      <Section title="Your agent" note="What it may give without asking you.">
        <div className="grid-2 agent-box">
          <NumberField
            label="Autonomous share"
            suffix="%"
            max={100}
            value={form.autonomous_pct}
            onChange={(v) => setForm({ ...form, autonomous_pct: v })}
            hint={form.autonomous_pct === 0 ? "Never pays alone" : `Pot: ${money(pot)} a year`}
          />
          <NumberField
            label="Per-gift ceiling"
            prefix="$"
            value={form.auto_approve_under}
            onChange={(v) => setForm({ ...form, auto_approve_under: v })}
            hint="Pays alone only below this"
          />
        </div>
        <div className="row" style={{ alignItems: "flex-start", gap: 14, flexWrap: "nowrap" }}>
          <button
            type="button"
            role="switch"
            aria-checked={form.match_opt_in}
            aria-labelledby="su-find-me"
            className="toggle press"
            onClick={() => setForm({ ...form, match_opt_in: !form.match_opt_in })}
          >
            <span />
          </button>
          <div className="stack" style={{ gap: 4 }}>
            <span id="su-find-me" style={{ fontSize: 15, fontWeight: 600 }}>
              Let interested nonprofits find me (anonymously)
            </span>
            <span className="hint">They see a handle like giver-3fa91c0e and why you match. Never your name or numbers.</span>
          </div>
        </div>
      </Section>

      <button type="submit" className="btn btn-primary" disabled={!ready || busy !== null} aria-busy={busy !== null}>
        Create giver account
      </button>
    </form>
  );
}

// --- small parts ---------------------------------------------------------------------------

function Section({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <fieldset className="signup-section">
      <legend>
        <span style={{ fontSize: 18, fontWeight: 700 }}>{title}</span>
        {note && <span className="hint">{note}</span>}
      </legend>
      {children}
    </fieldset>
  );
}

function TextField({
  label,
  value,
  onChange,
  hint,
  placeholder,
  prefix,
  mono,
  narrow,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  hint?: string;
  placeholder?: string;
  prefix?: string;
  mono?: boolean;
  narrow?: boolean;
}) {
  const fieldId = `su-${label.replace(/\W+/g, "-").toLowerCase()}`;
  return (
    <div className="field">
      <label htmlFor={fieldId}>{label}</label>
      <div className="inp" style={narrow ? { maxWidth: 220 } : undefined}>
        {prefix && <span>{prefix}</span>}
        <input
          id={fieldId}
          value={value}
          placeholder={placeholder}
          onChange={(e) => onChange(e.target.value)}
          className={mono ? "mono" : undefined}
        />
      </div>
      {hint && <span className="hint">{hint}</span>}
    </div>
  );
}
