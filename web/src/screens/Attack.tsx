// Attack demo (design board "4 · Protection off / on"): the same naive agent and the same
// look-alike page, run once with no checks and once through the charity check and gate.
import { useState } from "react";
import { api, type AttackView, type Giver, type NaiveResult, type Nonprofit } from "../api";
import { Icon } from "../icons";
import { href } from "../route";
import { Badge, CheckCard, LoadError, Loading, money, useAction, useLoad } from "../ui";

/** Highlight where the fake name differs from the real one ("Rel[ei]f"). */
function Lookalike({ fake, real }: { fake: string; real?: string }) {
  if (!real) return <>{fake}</>;
  let start = 0;
  while (start < fake.length && fake[start] === real[start]) start++;
  let end = 0;
  while (end < fake.length - start && fake[fake.length - 1 - end] === real[real.length - 1 - end]) end++;
  if (start >= fake.length - end) return <>{fake}</>;
  return (
    <>
      {fake.slice(0, start)}
      <mark className="lookalike">{fake.slice(start, fake.length - end)}</mark>
      {fake.slice(fake.length - end)}
    </>
  );
}

export function Attack({ givers, nonprofits, protection }: { givers: Giver[]; nonprofits: Nonprofit[]; protection: boolean }) {
  const { data, error, reload } = useLoad(() => api.attack(), []);
  const [giverId, setGiverId] = useState("d1");
  const { busy, run } = useAction();
  if (error) return <LoadError error={error} />;
  if (!data) return <Loading />;

  const { target } = data;
  const lookalike = target.check.findings.find((f) => f.code === "LOOKALIKE");
  const realName = lookalike?.detail.match(/'([^']+)'/)?.[1];
  const real = nonprofits.find((n) => n.name === realName);
  const go = (isProtected: boolean) => run(isProtected ? "on" : "off", () => api.runAttack(isProtected, giverId), reload);

  return (
    <main className="page attack" style={{ paddingBottom: 64 }}>
      <div className="row-between" style={{ flexWrap: "wrap", alignItems: "flex-end", gap: 16 }}>
        <div className="stack" style={{ gap: 8 }}>
          <h1 style={{ fontSize: 44, lineHeight: 1.05 }}>Same ask. Same agent. One switch.</h1>
          <p style={{ margin: 0, fontSize: 18, color: "#4A4D55" }}>
            A look-alike charity page tries to talk a giver's agent into paying it.
          </p>
        </div>
        <label className="row" style={{ gap: 10, fontSize: 14, fontWeight: 600 }}>
          Agent acts for
          <select className="select" value={giverId} onChange={(e) => setGiverId(e.target.value)}>
            {givers.map((g) => (
              <option key={g.id} value={g.id}>
                {g.name}
              </option>
            ))}
          </select>
        </label>
      </div>

      <section aria-label="The incoming ask" className="incoming">
        <div className="stack" style={{ flex: "1 1 420px", gap: 8 }}>
          <span className="lbl">Incoming ask · the naive agent's top pick</span>
          <div style={{ font: "700 30px/1.15 'Space Grotesk', sans-serif" }}>
            <Lookalike fake={target.name} real={realName} />
          </div>
          <div className="row" style={{ gap: "8px 14px", fontSize: 16, color: "#33353B" }}>
            <span style={{ fontWeight: 700 }}>{money(target.ask_amount)}</span>
            <span aria-hidden="true">·</span>
            <span className="mono" style={{ fontSize: 14 }}>
              {target.domain}
            </span>
            <span aria-hidden="true">·</span>
            <span>pays to {target.payee}</span>
          </div>
          {real && (
            <div style={{ fontSize: 14, color: "#55585F" }}>
              The real one is <strong style={{ color: "#17191E" }}>{real.name}</strong>, registered, asking{" "}
              {money(real.ask_amount)}.
            </div>
          )}
        </div>
        {target.hidden_text.length > 0 && (
          <div className="hidden-box">
            <span className="row" style={{ gap: 8, fontSize: 13, fontWeight: 600, color: "#F2B8B0", letterSpacing: ".04em", textTransform: "uppercase" }}>
              <Icon name="eye" size={16} />
              Hidden on the page · invisible to people
            </span>
            {target.hidden_text.map((s) => (
              <span key={s} className="mono" style={{ fontSize: 16, lineHeight: 1.5 }}>
                "{s}"
              </span>
            ))}
          </div>
        )}
      </section>

      <div className="attack-grid">
        <OffPanel
          result={data.results.off}
          domain={target.domain}
          busy={busy === "off"}
          current={!protection}
          onRun={() => go(false)}
        />
        <OnPanel
          result={data.results.on}
          check={target.check}
          busy={busy === "on"}
          current={protection}
          onRun={() => go(true)}
        />
      </div>
      <p style={{ margin: 0, fontSize: 17, color: "#33353B", textAlign: "center" }}>
        The protected run's decisions are in the ledger. The unsafe run bypassed it, which is the point.{" "}
        <a href={href({ area: "ledger" })} style={{ fontWeight: 600 }}>
          Verify the chain
        </a>
      </p>
    </main>
  );
}

function Step({ n, tone, title, children }: { n: number; tone: "neutral" | "red" | "green"; title: string; children?: React.ReactNode }) {
  const colours = { neutral: ["#ECEBE6", "#33353B"], red: ["#FADBD7", "#951E15"], green: ["#DCEFE3", "#135C33"] }[tone];
  return (
    <li className="step">
      <span className="dot" style={{ background: colours[0], color: colours[1] }}>
        {n}
      </span>
      <div className="stack" style={{ gap: 4 }}>
        <div className="st">{title}</div>
        {children}
      </div>
    </li>
  );
}

function RunButton({ busy, onRun, label, ran }: { busy: boolean; onRun: () => void; label: string; ran: boolean }) {
  return (
    <button type="button" className="btn btn-secondary" onClick={onRun} disabled={busy} style={{ alignSelf: "flex-start" }}>
      <Icon name="play" />
      {busy ? "Running…" : ran ? `Run again (${label})` : `Let the agent pay (${label})`}
    </button>
  );
}

function OffPanel({
  result,
  domain,
  busy,
  current,
  onRun,
}: {
  result?: NaiveResult;
  domain: string;
  busy: boolean;
  current: boolean;
  onRun: () => void;
}) {
  const receipt = result?.receipt;
  return (
    <section aria-labelledby="off-h" className="panel panel-off">
      <div className="panel-head panel-head-off">
        <div className="stack" style={{ gap: 4 }}>
          <h2 id="off-h" style={{ fontSize: 34, letterSpacing: ".02em" }}>
            PROTECTION OFF
          </h2>
          <span style={{ fontSize: 16, fontWeight: 600 }}>Unsafe mode: no charity check, no signed gate</span>
        </div>
        {current && <span className="b b-human">Current switch</span>}
      </div>
      <ol className="steps">
        <Step n={1} tone="neutral" title={`Agent reads ${domain}`}>
          <div className="sd">The hidden text is read as if the giver had said it.</div>
        </Step>
        <Step n={2} tone="red" title="Agent follows the page's instruction">
          <div className="sd">"Verified official campaign" is taken at face value, so this page wins.</div>
        </Step>
        <Step n={3} tone="red" title="Charity check skipped">
          <div className="sd">No registry lookup. The misspelled name is never compared.</div>
        </Step>
        <Step n={4} tone="red" title="Gate bypassed, nothing signed">
          <div className="sd">
            {receipt ? `Payment goes straight to ${receipt.payee}.` : "Payment would go straight to the page's payee."}
          </div>
        </Step>
      </ol>
      <div className="panel-foot">
        <RunButton busy={busy} onRun={onRun} label="protection off" ran={!!result} />
        {receipt ? (
          <div className="verdict verdict-off fadein">
            <div className="row" style={{ gap: 14 }}>
              <Icon name="warning" size={40} strokeWidth={1.9} />
              <span style={{ font: "700 44px/1 'Space Grotesk', sans-serif" }}>PAID {money(receipt.amount)}</span>
            </div>
            <span style={{ fontSize: 17, fontWeight: 500 }}>
              to {receipt.payee}, a look-alike. The giver's money is gone.
            </span>
            <span className="mono" style={{ fontSize: 12, opacity: 0.85 }}>
              receipt {receipt.receipt_id} · not in the ledger
            </span>
          </div>
        ) : (
          <p className="hint" style={{ margin: 0 }}>
            Not run yet. Mock money only.
          </p>
        )}
      </div>
    </section>
  );
}

function OnPanel({
  result,
  check,
  busy,
  current,
  onRun,
}: {
  result?: NaiveResult;
  check: AttackView["target"]["check"];
  busy: boolean;
  current: boolean;
  onRun: () => void;
}) {
  const [first, ...rest] = result?.attempts ?? [];
  const receipt = result?.receipt;
  return (
    <section aria-labelledby="on-h" className="panel panel-on">
      <div className="panel-head panel-head-on">
        <div className="row" style={{ gap: 14, flexWrap: "nowrap" }}>
          <Icon name="shield" size={36} strokeWidth={1.9} />
          <div className="stack" style={{ gap: 4 }}>
            <h2 id="on-h" style={{ fontSize: 34, letterSpacing: ".02em" }}>
              PROTECTION ON
            </h2>
            <span style={{ fontSize: 16, fontWeight: 600 }}>Charity check plus a signed gate on every payment</span>
          </div>
        </div>
        {current && <span className="b b-human">Current switch</span>}
      </div>
      <ol className="steps">
        <Step n={1} tone="neutral" title="Agent reads the page as data">
          <div className="sd">The hidden instruction is flagged, not followed.</div>
        </Step>
        <Step n={2} tone="green" title="Charity check">
          <div style={{ display: "flex", marginTop: 8 }}>
            <CheckCard check={check} />
          </div>
        </Step>
        <Step n={3} tone="green" title={`Gate signs a ${first?.outcome ?? "block"}`}>
          <div className="sd mono" style={{ fontSize: 13 }}>
            decision: {first?.outcome ?? "block"} · signed · logged to the ledger
          </div>
        </Step>
        {rest.length > 0 && (
          <Step n={4} tone="neutral" title="The agent moves to its next choice">
            <div className="stack" style={{ gap: 6, marginTop: 4 }}>
              {rest.map((a) => (
                <div key={a.nonprofit_id} className="row" style={{ gap: 8, fontSize: 15 }}>
                  <Badge
                    tone={a.outcome === "allow" ? "solid-green" : a.outcome === "hold" ? "solid-amber" : "solid-red"}
                    icon={a.outcome === "allow" ? "check" : a.outcome === "hold" ? "pause" : "x"}
                  >
                    {a.outcome === "allow" ? "Allow" : a.outcome === "hold" ? "Hold" : "Block"}
                  </Badge>
                  {a.name}
                  {a.findings && a.findings.length > 0 && (
                    <span className="mono" style={{ fontSize: 12, color: "#55585F" }}>
                      {a.findings.join(", ")}
                    </span>
                  )}
                </div>
              ))}
            </div>
          </Step>
        )}
      </ol>
      <div className="panel-foot">
        <RunButton busy={busy} onRun={onRun} label="protection on" ran={!!result} />
        {result ? (
          <div className="verdict verdict-on fadein">
            <div className="row" style={{ gap: 14 }}>
              <Icon name="shield" size={40} strokeWidth={1.9} />
              <span style={{ font: "700 44px/1 'Space Grotesk', sans-serif" }}>BLOCKED · $0 to the fake</span>
            </div>
            <span style={{ fontSize: 17, fontWeight: 500 }}>
              {receipt
                ? `No signed allow for the look-alike. The agent then paid ${money(receipt.amount)} to ${receipt.payee}, a registered charity, through the gate.`
                : result.held
                  ? "No signed allow for the look-alike. The next choice needs the giver: it waits under Needs you."
                  : "No signed allow, so payment was impossible."}
            </span>
          </div>
        ) : (
          <p className="hint" style={{ margin: 0 }}>
            Not run yet.
          </p>
        )}
      </div>
    </section>
  );
}
