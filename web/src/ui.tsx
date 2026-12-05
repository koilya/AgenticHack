// Shared components from the Hang component sheet: badges, check card, top bar, toasts.
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import type { Check, CheckDecision, FieldStatus, FunderStepStatus, Outcome, PolicyTag, Settings } from "./api";
import { Icon, Logo, type IconName } from "./icons";
import { href, type Route } from "./route";

// --- formatting ------------------------------------------------------------------------

export const money = (n: number) => `$${Math.round(n).toLocaleString("en-US")}`;

export const causeLabel = (cause: string) => {
  const words = cause.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
};

export const sentence = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** "14:02 UTC" (or "14:02:12 UTC" with seconds) from an ISO timestamp. */
export const utcTime = (iso: string | null | undefined, seconds = false) => {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toISOString().slice(11, seconds ? 19 : 16) + " UTC";
};

export const initials = (name: string) =>
  name
    .split(/[\s-]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]!.toUpperCase())
    .join("");

// --- badges --------------------------------------------------------------------------------

export type Tone =
  | "green"
  | "amber"
  | "red"
  | "agent"
  | "human"
  | "neutral"
  | "public"
  | "teal"
  | "self"
  | "missing"
  | "solid-green"
  | "solid-amber"
  | "solid-red"
  | "solid-agent";

export function Badge({
  tone,
  icon,
  children,
  className = "",
}: {
  tone: Tone;
  icon?: IconName;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span className={`b b-${tone} ${className}`}>
      {icon && <Icon name={icon} strokeWidth={tone.startsWith("solid") ? 2 : 1.8} />}
      {children}
    </span>
  );
}

const CHECK_BADGE: Record<CheckDecision, [Tone, IconName, string]> = {
  allow: ["solid-green", "check", "Allow"],
  ask: ["solid-amber", "question", "Ask"],
  block: ["solid-red", "x", "Block"],
};

export function CheckBadge({ decision, prefix = "" }: { decision: CheckDecision; prefix?: string }) {
  const [tone, icon, word] = CHECK_BADGE[decision];
  return (
    <Badge tone={tone} icon={icon}>
      {prefix}
      {prefix ? word.toLowerCase() : word}
    </Badge>
  );
}

const GATE_BADGE: Record<Outcome, [Tone, IconName, string]> = {
  allow: ["solid-green", "check", "Allow"],
  hold: ["solid-amber", "pause", "Hold"],
  block: ["solid-red", "x", "Block"],
};

export function GateBadge({ outcome }: { outcome: Outcome }) {
  const [tone, icon, word] = GATE_BADGE[outcome];
  return (
    <Badge tone={tone} icon={icon}>
      {word}
    </Badge>
  );
}

const TAG_BADGE: Record<PolicyTag, [Tone, IconName, string]> = {
  slightly_over: ["amber", "trend", "Slightly over"],
  new_interest: ["amber", "plus", "New interest"],
  needs_approval: ["amber", "person", "Needs approval"],
  autonomous: ["solid-agent", "robot", "Autonomous"],
};

export function TagBadge({ tag }: { tag: PolicyTag }) {
  const [tone, icon, word] = TAG_BADGE[tag];
  return (
    <Badge tone={tone} icon={icon}>
      {word}
    </Badge>
  );
}

export const STATUS: Record<FieldStatus, [Tone, IconName, string]> = {
  verified: ["green", "shield", "Verified"],
  public: ["public", "globe", "Public"],
  document_backed: ["teal", "document", "Document-backed"],
  self_declared: ["self", "pencil", "Self-declared"],
  conflict: ["amber", "warning", "Conflict · needs a person"],
  missing: ["missing", "missing", "Missing"],
};

export function StatusBadge({ status, short = false }: { status: FieldStatus; short?: boolean }) {
  const [tone, icon, word] = STATUS[status];
  return (
    <Badge tone={tone} icon={icon}>
      {short && status === "conflict" ? "Conflict" : word}
    </Badge>
  );
}

// --- charity check card ------------------------------------------------------------------

const CHECK_COLOURS: Record<CheckDecision, { bar: string; text: string; border: string }> = {
  allow: { bar: "#1D7344", text: "#17191E", border: "#E2E0D8" },
  ask: { bar: "#9A5D00", text: "#17191E", border: "#E2E0D8" },
  block: { bar: "#B4261B", text: "#951E15", border: "#EDB1A9" },
};

export function Score({ score, colour, size = 22 }: { score: number; colour?: string; size?: number }) {
  return (
    <span style={{ font: `700 ${size}px/1 'Space Grotesk', sans-serif`, color: colour }} className="num">
      {score}
      <span style={{ fontSize: size * 0.64, color: "#5E6067" }}>/100</span>
    </span>
  );
}

/** A fit score with its maximum in small type, like 3/9. */
export function FitScore({ score, max }: { score: number; max: number }) {
  return (
    <div style={{ textAlign: "right" }} title={`${score} of a possible ${max}`}>
      <div className="num" style={{ font: "700 26px/1 'Space Grotesk', sans-serif" }}>
        {score}
        <span style={{ fontSize: 14, fontWeight: 600, color: "#6B6E75" }}>/{max}</span>
      </div>
      <div className="lbl" style={{ fontSize: 11 }}>
        Fit score
      </div>
    </div>
  );
}

export function CheckCard({ check, emptyNote = "No findings." }: { check: Check; emptyNote?: string }) {
  const c = CHECK_COLOURS[check.decision];
  const penaltyColour = check.decision === "block" ? "#951E15" : "#714400";
  return (
    <div
      style={{
        flex: "1 1 280px",
        border: `${check.decision === "block" ? 1.5 : 1}px solid ${c.border}`,
        borderRadius: 12,
        padding: "14px 16px",
        display: "flex",
        flexDirection: "column",
        gap: 10,
        background: "#FFFFFF",
      }}
    >
      <div className="row-between">
        <span className="lbl">Charity check</span>
        <div className="row" style={{ gap: 10 }}>
          <CheckBadge decision={check.decision} />
          <Score score={check.score} colour={c.text} />
        </div>
      </div>
      <div className="meter" style={{ height: 6 }}>
        <div style={{ width: `${check.score}%`, background: c.bar }} />
      </div>
      {check.findings.length === 0 ? (
        <span className="hint">{emptyNote}</span>
      ) : (
        <div>
          {check.findings.map((f) => (
            <div className="find" key={f.code}>
              <span className="code">{f.code}</span>
              <span>{f.detail}</span>
              {f.penalty > 0 ? (
                <span className="mono" style={{ fontWeight: 600, color: penaltyColour }}>
                  −{f.penalty}
                </span>
              ) : (
                <span className="mono hint">note</span>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// --- toasts ------------------------------------------------------------------------------

type ToastKind = "success" | "error" | "info" | "warning";
interface Toast {
  id: number;
  kind: ToastKind;
  text: string;
}
const ToastContext = createContext<(kind: ToastKind, text: string) => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const next = useRef(1);
  const show = useCallback((kind: ToastKind, text: string) => {
    const id = next.current++;
    setToasts((all) => [...all, { id, kind, text }]);
    setTimeout(() => setToasts((all) => all.filter((t) => t.id !== id)), 6000);
  }, []);
  const icons: Record<ToastKind, IconName> = {
    success: "check",
    error: "x",
    info: "info",
    warning: "warning",
  };
  return (
    <ToastContext.Provider value={show}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast toast-${t.kind} fadein`}>
            <Icon name={icons[t.kind]} size={18} strokeWidth={2} />
            <span>{t.text}</span>
            <button
              type="button"
              aria-label="Dismiss"
              onClick={() => setToasts((all) => all.filter((x) => x.id !== t.id))}
            >
              <Icon name="x" size={14} strokeWidth={2.2} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);

// --- agent runs (S4 funders, S6 events) ------------------------------------------------------

const STEP_LOOK: Record<FunderStepStatus, [IconName, string]> = {
  waiting: ["clock", "#8A8D94"],
  running: ["play", "#3B36A8"],
  done: ["check", "#1D7344"],
  skipped: ["pause", "#55585F"],
  failed: ["warning", "#9A5D00"],
};

/** An agent's steps as they run: icon, label and what each found. */
export function RunSteps({
  steps,
}: {
  steps: { key: string; label: string; status: FunderStepStatus; detail: string }[];
}) {
  if (steps.length === 0) return null;
  return (
    <ol className="stack" style={{ listStyle: "none", margin: 0, padding: 0, gap: 6 }} aria-live="polite">
      {steps.map((step) => {
        const [icon, colour] = STEP_LOOK[step.status];
        return (
          <li key={step.key} className="row" style={{ gap: 10, flexWrap: "nowrap", fontSize: 15 }}>
            <Icon name={icon} size={18} style={{ color: colour, flex: "none" }} />
            <span style={{ fontWeight: 600, flex: "none" }}>{step.label}</span>
            <span style={{ color: "#55585F", minWidth: 0 }}>
              {step.detail || (step.status === "running" ? "working…" : "")}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

/** Reloads every 1.5 s while an agent run is in progress. */
export function usePollWhileRunning(running: boolean, reload: () => void, data: unknown) {
  useEffect(() => {
    if (!running) return;
    const timer = window.setTimeout(reload, 1500);
    return () => window.clearTimeout(timer);
  }, [running, data, reload]);
}

// --- data loading ------------------------------------------------------------------------

export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let live = true;
    load().then(
      (d) => live && (setData(d), setError(null)),
      (e: Error) => live && setError(e.message),
    );
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, version]);
  const reload = useCallback(() => setVersion((v) => v + 1), []);
  return { data, error, reload };
}

/** Run an action, show its error as a toast, and report whether it is still running. */
export function useAction() {
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const run = useCallback(
    async <T,>(key: string, action: () => Promise<T>, onDone?: (result: T) => void) => {
      setBusy(key);
      try {
        const result = await action();
        onDone?.(result);
        return result;
      } catch (e) {
        toast("error", (e as Error).message);
        return undefined;
      } finally {
        setBusy(null);
      }
    },
    [toast],
  );
  return { busy, run };
}

export function LoadError({ error }: { error: string }) {
  return (
    <div className="card" style={{ padding: 24, borderColor: "#EDB1A9", background: "#FDF0EE" }}>
      <strong>Could not load this screen.</strong>
      <p className="hint" style={{ margin: "6px 0 0" }}>
        {error}. Is the API running? <span className="mono">uv run --env-file .env uvicorn server:app</span>
      </p>
    </div>
  );
}

export function Loading() {
  return <p className="hint">Loading…</p>;
}

// --- top bar -----------------------------------------------------------------------------

export interface Account {
  kind: "giver" | "nonprofit" | "audit";
  id?: string;
  name: string;
  note?: string;
}

export function TopBar({
  route,
  settings,
  onProtection,
  account,
  switchTo,
  nav,
  right,
}: {
  route: Route;
  settings: Settings | null;
  onProtection: (on: boolean) => void;
  account: Account | null;
  switchTo: { label: string; accounts: (Account & { route: Route })[] }[];
  nav?: ReactNode;
  right?: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const menu = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (!menu.current?.contains(e.target as Node)) setOpen(false);
    };
    const escape = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);
  useEffect(() => setOpen(false), [route]);

  const on = settings?.protection ?? true;
  const avatarColours =
    account?.kind === "giver"
      ? { background: "#E9E7FB", color: "#3B36A8" }
      : account?.kind === "nonprofit"
        ? { background: "#F1E9DD", color: "#6B4A1E" }
        : { background: "#17191E", color: "#FFFFFF" };

  return (
    <header className="topbar">
      <div className="topbar-in">
        <a href={href({ area: "home" })} aria-label="HAND home" className="brand">
          <Logo />
          <span>HAND</span>
        </a>
        {nav}
        <div style={{ flex: "1 1 0" }} />
        {settings && (
          <div role="group" aria-label="Demo controls" className="demo-pill">
            <span className="lbl" style={{ fontSize: 11 }}>
              Demo
            </span>
            <span className="mono" style={{ fontSize: 12, color: "#55585F" }}>
              LLM {settings.llm_mode} · search {settings.live_search} · {settings.store}
            </span>
            <button
              type="button"
              aria-pressed={on}
              className={`press protection ${on ? "protection-on" : "protection-off"}`}
              onClick={() => onProtection(!on)}
              title="Protection switches the naive agent on the Attack demo between the gate and no checks"
            >
              <Icon name={on ? "shield" : "warning"} size={16} strokeWidth={1.9} />
              Protection {on ? "ON" : "OFF"}
              <span aria-hidden="true" className="switch-track">
                <span />
              </span>
            </button>
          </div>
        )}
        {right}
        {account && (
          <div style={{ position: "relative" }} ref={menu}>
            <button
              type="button"
              className="acct"
              aria-haspopup="menu"
              aria-expanded={open}
              onClick={() => setOpen(!open)}
            >
              <span aria-hidden="true" className="avatar" style={avatarColours}>
                {account.kind === "audit" ? <Icon name="link" size={16} /> : initials(account.name)}
              </span>
              <span>{account.name}</span>
              <Icon name="chevronDown" size={16} strokeWidth={2} />
            </button>
            {open && (
              <div role="menu" className="pop menu">
                <div className="menu-head">
                  <span className="lbl" style={{ fontSize: 11 }}>
                    {account.kind === "giver"
                      ? "Giver account"
                      : account.kind === "nonprofit"
                        ? "Nonprofit account"
                        : "Audit"}
                  </span>
                  <span style={{ fontSize: 15, fontWeight: 700 }}>{account.name}</span>
                  {account.note && <span className="hint">{account.note}</span>}
                </div>
                {switchTo.map((group) => (
                  <div key={group.label} className="menu-group">
                    <span className="lbl menu-label">{group.label}</span>
                    {group.accounts.map((a) => (
                      <a role="menuitem" className="mi" key={a.name} href={href(a.route)}>
                        <Icon name={a.kind === "giver" ? "person" : a.kind === "audit" ? "link" : "switch"} />
                        {a.name}
                      </a>
                    ))}
                  </div>
                ))}
                <a role="menuitem" className="mi" href={href({ area: "home" })}>
                  <Icon name="signOut" />
                  Switch role
                </a>
              </div>
            )}
          </div>
        )}
      </div>
    </header>
  );
}

export function Tabs({ tabs }: { tabs: { label: string; route: Route; on: boolean }[] }) {
  return (
    <nav className="tabs" aria-label="Sections">
      {tabs.map((t) => (
        <a key={t.label} href={href(t.route)} className={`tab ${t.on ? "tab-on" : ""}`} aria-current={t.on ? "page" : undefined}>
          {t.label}
        </a>
      ))}
    </nav>
  );
}
