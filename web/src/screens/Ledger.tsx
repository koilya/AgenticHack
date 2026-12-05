// Audit ledger (design board "5 · Audit ledger"): read-only. The only screen that shows
// giver ids. Verify chain recomputes every hash on the server.
import { useState } from "react";
import { api, type LedgerEntry, type VerifyResult } from "../api";
import { Icon } from "../icons";
import { LoadError, Loading, money, useAction, useLoad, utcTime } from "../ui";

const TYPES = ["decision", "approval", "payment", "match_route", "document", "proof"] as const;

function outcome(e: LedgerEntry): [string, string] {
  switch (e.type) {
    case "decision": {
      const check = (e.check as { decision?: string } | undefined)?.decision;
      if (e.outcome === "block" && check !== "block") return ["quiet decline", "o-neutral"];
      const tone = { allow: "o-green", hold: "o-amber", block: "o-red" }[e.outcome as string] ?? "o-neutral";
      return [String(e.outcome), tone];
    }
    case "approval":
      return ["approved by giver", "o-green"];
    case "payment":
      return e.autonomous ? ["paid · autonomous", "o-agent"] : ["paid", "o-green"];
    case "match_route":
      return ["routed", "o-neutral"];
    case "document":
      return e.accepted ? ["accepted", "o-green"] : ["rejected", "o-red"];
    case "proof":
      return ["stored", "o-neutral"];
    default:
      return ["—", "o-neutral"];
  }
}

const short = (hash: string) => `${hash.slice(0, 4)}…${hash.slice(-4)}`;

export function Ledger() {
  const { data, error, reload } = useLoad(() => api.ledger(), []);
  const [filter, setFilter] = useState<string>("all");
  const [raw, setRaw] = useState(false);
  const [verified, setVerified] = useState<VerifyResult | null>(null);
  const { busy, run } = useAction();
  if (error) return <LoadError error={error} />;
  if (!data) return <Loading />;

  const entries = data.entries;
  const rows = [...entries].reverse().filter((e) => filter === "all" || e.type === filter);
  const verify = () =>
    run("verify", () => api.verifyChain(), (r) => {
      setVerified(r);
      reload();
    });
  const ok = verified?.ok;
  const panel =
    verified === null
      ? { bg: "#FFFFFF", fg: "#17191E", border: "#E2E0D8", btnBg: "#17191E", btnFg: "#FFFFFF" }
      : ok
        ? { bg: "#1D7344", fg: "#FFFFFF", border: "#1D7344", btnBg: "#FFFFFF", btnFg: "#135C33" }
        : { bg: "#B4261B", fg: "#FFFFFF", border: "#B4261B", btnBg: "#FFFFFF", btnFg: "#951E15" };

  return (
    <main className="page" style={{ gap: 24 }}>
      <div className="row-between" style={{ flexWrap: "wrap", alignItems: "flex-end", gap: "16px 24px" }}>
        <div className="stack" style={{ gap: 8 }}>
          <h1 style={{ fontSize: 40, lineHeight: 1.1 }}>Ledger</h1>
          <p style={{ margin: 0, fontSize: 16, color: "#4A4D55" }}>
            Append-only. Each entry carries the hash of the one before it, so any edit breaks the chain.
          </p>
        </div>
        <div className="row store-box">
          <span className="lbl">Store</span>
          <span className="b o-neutral mono">{data.store}</span>
          <span className="mono" style={{ fontSize: 13, color: "#33353B", overflowWrap: "anywhere" }}>
            {data.location}
          </span>
          {data.store_wanted !== data.store && (
            <span className="hint">({data.store_wanted} unavailable, fell back)</span>
          )}
        </div>
      </div>

      <section
        aria-label="Verify chain"
        aria-live="polite"
        className="verify"
        style={{ background: panel.bg, color: panel.fg, borderColor: panel.border }}
      >
        <div className="row" style={{ flex: "1 1 520px", gap: 16, flexWrap: "nowrap" }}>
          <Icon name={verified === null ? "link" : ok ? "shield" : "linkBroken"} size={40} strokeWidth={1.8} />
          <div className="stack" style={{ gap: 8 }}>
            <span style={{ font: "700 26px/1.15 'Space Grotesk', sans-serif" }}>
              {verified === null
                ? "Check that nothing was edited"
                : ok
                  ? "Chain verified: every hash recomputes"
                  : "Chain broken: an entry was edited, removed or reordered"}
            </span>
            <span className="mono" style={{ fontSize: 13, opacity: 0.85 }}>
              {verified
                ? `${verified.count} entries · head ${short(verified.head)} · checked ${utcTime(verified.checked_at, true)}`
                : `${entries.length} entries · recomputes sha256(prev_hash + entry) for each line`}
            </span>
          </div>
        </div>
        <button
          type="button"
          className="btn"
          onClick={verify}
          disabled={busy === "verify"}
          style={{ minHeight: 54, padding: "0 24px", fontSize: 17, borderRadius: 12, background: panel.btnBg, color: panel.btnFg }}
        >
          <Icon name="link" />
          {busy === "verify" ? "Verifying…" : verified ? "Verify chain again" : "Verify chain"}
        </button>
      </section>

      <section aria-label="Entries" className="card" style={{ overflow: "hidden" }}>
        <div className="row-between" style={{ flexWrap: "wrap", gap: 14, padding: "16px 20px", background: "#FAF9F6" }}>
          <div role="group" aria-label="Filter by type" className="row" style={{ gap: 8 }}>
            {["all", ...TYPES].map((t) => (
              <button
                key={t}
                type="button"
                className={filter === t ? "chip-on" : "chip-off"}
                aria-pressed={filter === t}
                onClick={() => setFilter(t)}
              >
                {t === "all" ? "All" : t}{" "}
                <span className="n">{t === "all" ? entries.length : entries.filter((e) => e.type === t).length}</span>
              </button>
            ))}
          </div>
          <div role="group" aria-label="View" className="seg" style={{ width: 280 }}>
            <span aria-hidden="true" className={`seg-thumb ${raw ? "thumb-r" : "thumb-l"}`} />
            <button type="button" className="press" aria-pressed={!raw} onClick={() => setRaw(false)}>
              Table
            </button>
            <button type="button" className="press" aria-pressed={raw} onClick={() => setRaw(true)}>
              Raw entries
            </button>
          </div>
        </div>
        {entries.length === 0 ? (
          <p className="hint" style={{ padding: 20, margin: 0 }}>
            The ledger is empty. Every decision, approval, payment, routed ask, document and proof lands here.
          </p>
        ) : raw ? (
          <pre className="mono fadein raw">{rows.map((e) => JSON.stringify(e)).join("\n")}</pre>
        ) : (
          <div className="fadein" style={{ overflowX: "auto" }}>
            <div role="table" aria-label="Ledger entries" style={{ minWidth: 1180 }}>
              <div role="row" className="ledger-row ledger-head">
                {["Type", "Time UTC", "Ask id", "Giver", "Nonprofit", "Amount", "Outcome", "Hash"].map((h) => (
                  <span role="columnheader" key={h}>
                    {h}
                  </span>
                ))}
              </div>
              {rows.map((e) => {
                const [label, tone] = outcome(e);
                return (
                  <div role="row" className="ledger-row" key={e.entry_hash}>
                    <span role="cell">
                      <span className="t">{e.type}</span>
                    </span>
                    <span role="cell" className="cell-m">
                      {utcTime(e.timestamp, true).replace(" UTC", "")}
                    </span>
                    <span role="cell" className="cell-m">
                      {(e.ask_id as string) ?? "—"}
                    </span>
                    <span role="cell" className="cell-m">
                      {(e.donor_id as string) ?? (e.handle as string) ?? "—"}
                    </span>
                    <span role="cell" className="cell-m">
                      {(e.nonprofit_id as string) ?? "—"}
                    </span>
                    <span role="cell" style={{ fontWeight: 600, fontVariantNumeric: "tabular-nums" }}>
                      {typeof e.amount === "number" ? money(e.amount) : "—"}
                    </span>
                    <span role="cell">
                      <span className={`b ${tone}`}>{label}</span>
                    </span>
                    <span role="cell" className="cell-m" style={{ color: "#55585F" }}>
                      {short(e.entry_hash)}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </section>
      <p className="row" style={{ margin: 0, gap: 8, fontSize: 14, color: "#4A4D55" }}>
        <Icon name="lock" size={16} />
        Giver ids are internal. Only the audit view shows them, never a nonprofit or giver account. Routed asks show
        the anonymous handle.
      </p>
    </main>
  );
}
