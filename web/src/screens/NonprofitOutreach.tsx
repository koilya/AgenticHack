// Nonprofit · Outreach (design board "2 · Nonprofit · Outreach"): public prospects with
// sourced reasons, and, behind a privacy boundary, anonymous interested givers.
// Stage S4 adds "Funders found on the web": a live search, graph build and ranking of
// real organisations, run from a button.
import { useState } from "react";
import { api, type FundersView, type OutreachView } from "../api";
import { Icon } from "../icons";
import { href } from "../route";
import {
  Badge,
  LoadError,
  Loading,
  money,
  RunSteps,
  useAction,
  useLoad,
  usePollWhileRunning,
  useToast,
} from "../ui";

export function NonprofitOutreach({ id }: { id: string }) {
  const { data, error, reload } = useLoad(() => api.outreach(id), [id]);
  if (error) return <LoadError error={error} />;
  if (!data) return <Loading />;
  const { nonprofit } = data;

  return (
    <main className="page" style={{ gap: 40 }}>
      <section aria-labelledby="outreach-h" className="stack" style={{ gap: 18 }}>
        <div className="row-between" style={{ flexWrap: "wrap", alignItems: "flex-end", gap: "16px 24px" }}>
          <div className="stack" style={{ gap: 8 }}>
            <h1 id="outreach-h" style={{ fontSize: 40, lineHeight: 1.1 }}>
              Outreach
            </h1>
            <p style={{ margin: 0, fontSize: 16, color: "#4A4D55" }}>
              Two separate sources. Public records name people. The platform never names a giver.
            </p>
          </div>
          <div className="row asking">
            <span className="lbl" style={{ color: "#6B5A43" }}>
              Asking for
            </span>
            <span style={{ fontWeight: 600, color: "#17191E" }}>{nonprofit.campaign}</span>
            <span aria-hidden="true" className="np-dot">
              ·
            </span>
            <span className="num" style={{ fontWeight: 700, color: "#17191E" }}>
              {money(nonprofit.ask_amount)}
            </span>
            <a href={href({ area: "nonprofit", id, page: "profile" })} style={{ fontSize: 14, fontWeight: 600 }}>
              Check your profile first
            </a>
          </div>
        </div>

        <Funders id={id} />

        <div className="row" style={{ gap: 24, alignItems: "stretch" }}>
          <Prospects id={id} view={data} />
          <Givers id={id} view={data} onSent={reload} />
        </div>
      </section>
    </main>
  );
}

function Prospects({ id, view }: { id: string; view: OutreachView }) {
  return (
    <div className="stack" style={{ flex: "1 1 560px", minWidth: 0, gap: 14 }}>
      <div className="row-between">
        <h3 style={{ fontSize: 20 }}>Public prospects</h3>
        <span style={{ fontSize: 13, color: "#55585F" }}>Top 3 from public records · every reason cites its source</span>
      </div>
      {view.prospects.length === 0 && (
        <div className="card" style={{ padding: 20 }}>
          <span className="hint">No public records match this cause yet.</span>
        </div>
      )}
      {view.prospects.map((p) => {
        return (
          <article key={p.prospect_id} className="card stack" style={{ padding: 20, gap: 14 }}>
            <div className="row" style={{ gap: 14, flexWrap: "nowrap" }}>
              <span className={`rank ${p.rank === 1 ? "rank-1" : ""}`}>{p.rank}</span>
              <div style={{ flex: "1 1 auto", minWidth: 0 }}>
                <div style={{ fontSize: 19, fontWeight: 700 }}>{p.name}</div>
                <div style={{ fontSize: 14, color: "#55585F" }}>
                  {p.reasons.length} public record{p.reasons.length > 1 ? "s" : ""} cited
                </div>
              </div>
              <div style={{ textAlign: "right" }}>
                <div className="num" style={{ font: "700 26px/1 'Space Grotesk', sans-serif" }}>
                  {p.score}
                </div>
                <div className="lbl" style={{ fontSize: 11 }}>
                  Fit score
                </div>
              </div>
            </div>
            <ul className="reasons">
              {p.reasons.map((r) => (
                <li key={r.source_id}>
                  <span style={{ fontSize: 15 }}>
                    {r.text.endsWith(` (${r.source})`) ? r.text.slice(0, -(r.source.length + 3)) : r.text}
                  </span>
                  <span className="src">
                    <Icon name="link" />
                    Source: {r.source} · <span className="mono">{r.source_id}</span>
                  </span>
                </li>
              ))}
            </ul>
            <Draft id={id} prospectId={p.prospect_id} />
          </article>
        );
      })}
    </div>
  );
}

/** "Draft outreach text", then an editable draft with Copy. Works for prospects and funders. */
function Draft({ id, prospectId }: { id: string; prospectId: string }) {
  const [draft, setDraft] = useState<string | undefined>(undefined);
  const { busy, run } = useAction();
  const toast = useToast();
  if (draft === undefined) {
    return (
      <div>
        <button
          type="button"
          className="btn btn-sm btn-secondary"
          disabled={busy === prospectId}
          onClick={() => run(prospectId, () => api.draft(id, prospectId), (r) => setDraft(r.text))}
        >
          {busy === prospectId ? "Drafting…" : "Draft outreach text"}
        </button>
      </div>
    );
  }
  return (
    <div className="stack fadein" style={{ gap: 8, borderTop: "1px solid #ECEAE3", paddingTop: 14 }}>
      <label htmlFor={`draft-${prospectId}`} className="lbl">
        Draft outreach text · editable
      </label>
      <textarea
        id={`draft-${prospectId}`}
        rows={9}
        className="draft"
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
      />
      <div className="row">
        <button
          type="button"
          className="btn btn-sm btn-primary"
          onClick={() =>
            navigator.clipboard.writeText(draft).then(
              () => toast("success", "Copied."),
              () => toast("error", "Could not copy: select the text instead."),
            )
          }
        >
          Copy text
        </button>
        <button type="button" className="btn btn-sm btn-secondary" onClick={() => setDraft(undefined)}>
          Close draft
        </button>
      </div>
    </div>
  );
}

// --- stage S4: funders found on the web --------------------------------------------------

const KIND_LABEL: Record<FundersView["funders"][number]["kind"], string> = {
  foundation: "Foundation",
  corporate: "Company giving",
  government: "Government",
  other_org: "Organisation",
};

function Funders({ id }: { id: string }) {
  const { data, error, reload } = useLoad(() => api.funders(id), [id]);
  const { busy, run } = useAction();
  const running = data?.status === "running";
  usePollWhileRunning(running, reload, data);
  if (error) return <LoadError error={error} />;
  if (!data) return <Loading />;

  const started = data.status === "done" || data.status === "failed";
  return (
    <section aria-labelledby="funders-h" className="card stack" style={{ padding: 22, gap: 16 }}>
      <div className="row-between" style={{ flexWrap: "wrap", gap: 12 }}>
        <div className="stack" style={{ gap: 4 }}>
          <h3 id="funders-h" style={{ fontSize: 20 }}>
            Funders found on the web
          </h3>
          <span style={{ fontSize: 14, color: "#55585F" }}>
            Real organisations from a live search, linked through a knowledge graph. Never people. Not verified by
            the platform: check each source before you reach out.
          </span>
        </div>
        {data.live_search && (
          <button
            type="button"
            className="btn btn-sm btn-primary"
            disabled={running || busy === "find"}
            onClick={() => run("find", () => api.findFunders(id), reload)}
          >
            <Icon name={started ? "switch" : "globe"} />
            {running ? "Searching…" : started ? "Search again" : "Find funders"}
          </button>
        )}
      </div>

      {data.status === "off" && (
        <p className="hint" style={{ margin: 0 }}>
          Live search is off. Set <span className="mono">LIVE_SEARCH=on</span> in <span className="mono">.env</span>{" "}
          and restart the server to search the web for funders.
        </p>
      )}

      <RunSteps steps={data.steps} />

      {data.error && <p className="hint" style={{ margin: 0, color: "#B4261B" }}>{data.error}</p>}

      {data.status === "done" && data.funders.length === 0 && (
        <p className="hint" style={{ margin: 0 }}>
          No funding organisations were found in the search results. Try again later, or add your location to the
          profile so the search can look closer to home.
        </p>
      )}

      {data.funders.map((f) => (
        <article key={f.prospect_id} className="card stack fadein" style={{ padding: 20, gap: 14 }}>
          <div className="row" style={{ gap: 14, flexWrap: "nowrap" }}>
            <span className={`rank ${f.rank === 1 ? "rank-1" : ""}`}>{f.rank}</span>
            <div style={{ flex: "1 1 auto", minWidth: 0 }}>
              <div style={{ fontSize: 19, fontWeight: 700 }}>{f.name}</div>
              <div className="row" style={{ gap: 8, marginTop: 4 }}>
                <Badge tone="public">{KIND_LABEL[f.kind]}</Badge>
                <Badge tone="self" icon="globe">
                  Found on the web · not verified
                </Badge>
              </div>
            </div>
            <div style={{ textAlign: "right" }}>
              <div className="num" style={{ font: "700 26px/1 'Space Grotesk', sans-serif" }}>
                {f.score}
              </div>
              <div className="lbl" style={{ fontSize: 11 }}>
                Fit score
              </div>
            </div>
          </div>
          <ul className="reasons">
            {f.reasons.map((r) => (
              <li key={r.source_id}>
                <span style={{ fontSize: 15 }}>
                  {r.text.endsWith(` (${r.source})`) ? r.text.slice(0, -(r.source.length + 3)) : r.text}
                </span>
                <span className="src">
                  <Icon name="link" />
                  Source:{" "}
                  <a href={r.url} target="_blank" rel="noopener noreferrer">
                    {r.source}
                  </a>{" "}
                  · <span className="mono">{r.source_id}</span>
                </span>
              </li>
            ))}
          </ul>
          <Draft id={id} prospectId={f.prospect_id} />
        </article>
      ))}

      {data.status === "done" && data.funders.length > 0 && (
        <span style={{ fontSize: 13, color: "#55585F" }}>
          Ranked {data.engine === "graph" ? "by the knowledge graph" : "by the rules"} · top {data.funders.length} ·
          every reason links to the page it came from
        </span>
      )}
    </section>
  );
}

function Givers({ id, view, onSent }: { id: string; view: OutreachView; onSent: () => void }) {
  const { busy, run } = useAction();
  const toast = useToast();
  const asked = view.givers.filter((g) => g.sent).length;
  return (
    <div className="boundary">
      <div className="boundary-strip">
        <span className="boundary-lock" aria-hidden="true">
          <Icon name="lock" size={18} strokeWidth={1.9} />
        </span>
        <div className="stack" style={{ gap: 2 }}>
          <div style={{ fontWeight: 700, fontSize: 15, letterSpacing: ".04em", textTransform: "uppercase" }}>
            Privacy boundary
          </div>
          <div style={{ fontSize: 14, color: "#E2E3E7" }}>
            Givers stay anonymous. No names, budgets, caps or rules cross this line.
          </div>
        </div>
      </div>
      <div className="boundary-body">
        <div className="row-between">
          <h3 style={{ fontSize: 20 }}>Interested givers on the platform</h3>
          {view.givers.length > 0 && (
            <span className="b b-neutral">
              {asked} of {view.givers.length} asked
            </span>
          )}
        </div>
        {view.givers.length === 0 && (
          <div className="card" style={{ padding: 18 }}>
            <span className="hint">No opted-in giver matches your cause yet.</span>
          </div>
        )}
        {view.givers.map((g) => (
          <article key={g.handle} className="card stack fadein" style={{ padding: 18, gap: 12 }}>
            <div className="row" style={{ gap: 12, flexWrap: "nowrap" }}>
              <span aria-hidden="true" className="anon">
                <Icon name="eyeOff" size={20} />
              </span>
              <span className="mono" style={{ flex: "1 1 auto", fontSize: 17, fontWeight: 600 }}>
                {g.handle}
              </span>
              <span className={`b ${g.strength === "high" ? "strength-high" : "strength-medium"}`}>
                {g.strength === "high" ? "High" : "Medium"}
              </span>
            </div>
            <ul className="row basis">
              {g.basis.map((b) => (
                <li key={b} className="b b-neutral">
                  {b}
                </li>
              ))}
            </ul>
            {g.sent ? (
              <div className="row" style={{ gap: 10 }}>
                <span className="b b-green" style={{ height: 36, padding: "0 14px", fontSize: 14 }}>
                  <Icon name="check" strokeWidth={2} />
                  Ask sent through the platform
                </span>
                <span style={{ fontSize: 13, color: "#55585F" }}>Logged as match_route · their agent decides</span>
              </div>
            ) : (
              <div>
                <button
                  type="button"
                  className="btn btn-sm btn-primary"
                  disabled={busy === g.handle}
                  onClick={() =>
                    run(g.handle, () => api.sendToGiver(id, g.handle), (r) => {
                      toast("success", `Ask for ${money(r.amount)} sent through the platform. Their agent decides.`);
                      onSent();
                    })
                  }
                >
                  <Icon name="send" />
                  Send ask through the platform
                </button>
              </div>
            )}
          </article>
        ))}
        <p className="row" style={{ margin: 0, gap: 8, alignItems: "flex-start", flexWrap: "nowrap", fontSize: 14, color: "#3D3F45", lineHeight: 1.45 }}>
          <Icon name="lock" size={16} style={{ flex: "none", marginTop: 2 }} />
          Givers are anonymous. Only givers who opted in to being found appear here, and their agent decides whether to
          respond. You are not told the outcome.
        </p>
      </div>
    </div>
  );
}
