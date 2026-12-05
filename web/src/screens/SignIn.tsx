// Sign in (design board "0 · Sign in"): a role picker. There is no authentication in this
// demo, so the email and password form from the design is left out on purpose. New accounts
// come from the sign-up screens (screens/SignUp.tsx).
import { useEffect, useMemo, useState } from "react";
import { api, type Giver, type Mandate, type Nonprofit } from "../api";
import { Icon, Logo } from "../icons";
import { href } from "../route";
import { causeLabel, initials, money } from "../ui";

function giverNote(m: Mandate): string {
  const causes = m.causes.map((c) => causeLabel(c).toLowerCase()).join(" and ");
  const agent = m.autonomous_pct === 0 ? "agent never pays alone" : `agent gives under ${money(m.auto_approve_under)}`;
  return `${causes.charAt(0).toUpperCase()}${causes.slice(1)} · ${agent}${m.match_opt_in ? "" : " · hidden from nonprofits"}`;
}

// The demo starts from a few accounts: the wildfire fund of cases A and C, Catalytic Impact
// Foundation, and the giver whose agent runs cases A, B and D2 (SPEC.md section 11). Every
// other account, sign-ups included, stays in the data and in the account menu at the top right.
const DEMO_NONPROFITS = ["n1", "n14"];
const DEMO_GIVERS = ["d1"];

function featured<T extends { id: string }>(all: T[], ids: string[]): T[] {
  const hits = ids.map((id) => all.find((a) => a.id === id)).filter((a): a is T => a !== undefined);
  return hits.length > 0 ? hits : all.slice(0, 1);
}

export function SignIn({ givers: allGivers, nonprofits: allNonprofits }: { givers: Giver[]; nonprofits: Nonprofit[] }) {
  const givers = useMemo(() => featured(allGivers, DEMO_GIVERS), [allGivers]);
  const nonprofits = useMemo(() => featured(allNonprofits, DEMO_NONPROFITS), [allNonprofits]);
  const [role, setRole] = useState<"np" | "giver">("np");
  const [notes, setNotes] = useState<Record<string, string>>({});
  useEffect(() => {
    givers.forEach((g) =>
      api.giver(g.id).then(
        (v) => setNotes((n) => ({ ...n, [g.id]: giverNote(v.mandate) })),
        () => {},
      ),
    );
  }, [givers]);

  const np = role === "np";
  const accounts = np
    ? nonprofits.map((n) => ({
        key: n.id,
        name: n.name,
        note: `${causeLabel(n.cause)} · ${n.campaign}`,
        to: href({ area: "nonprofit", id: n.id, page: "profile" }),
      }))
    : givers.map((g) => ({ key: g.id, name: g.name, note: notes[g.id] ?? "Giver", to: href({ area: "giver", id: g.id }) }));

  return (
    <div className="signin">
      <section aria-label="About HAND" className="signin-about">
        <div className="row" style={{ gap: 12 }}>
          <Logo size={36} />
          <span style={{ font: "700 30px/1 'Space Grotesk', Inter, sans-serif", letterSpacing: "-0.02em" }}>HAND</span>
        </div>
        <div className="stack" style={{ gap: 32, maxWidth: 560 }}>
          <h1 style={{ fontSize: 56, lineHeight: 1.02 }}>
            Agents act.
            <br />
            People stay in charge.
          </h1>
          <ul className="signin-points">
            <li>
              <span aria-hidden="true">
                <Icon name="shield" size={20} strokeWidth={1.9} />
              </span>
              <span>
                <strong>Nonprofits</strong> build a profile that giver agents can check against the registry.
              </span>
            </li>
            <li>
              <span aria-hidden="true">
                <Icon name="lock" size={20} strokeWidth={1.9} />
              </span>
              <span>
                <strong>Givers</strong> set private rules. Their agent gives small amounts inside them and asks about the
                rest.
              </span>
            </li>
            <li>
              <span aria-hidden="true">
                <Icon name="link" size={20} strokeWidth={1.9} />
              </span>
              <span>
                <strong>Every</strong> allow, hold and block is signed and written to a ledger nobody can edit.
              </span>
            </li>
          </ul>
        </div>
        <p style={{ margin: 0, fontSize: 14, color: "#5C5245" }}>
          Hackathon demo. The nonprofits are real charities, apart from two fakes. Givers and prospects are invented,
          and no money moves.
        </p>
      </section>

      <section aria-labelledby="signin-h" className="signin-pick">
        <div className="card signin-card">
          <div className="stack" style={{ gap: 6 }}>
            <h2 id="signin-h" style={{ fontSize: 30 }}>
              Choose an account
            </h2>
            <p style={{ margin: 0, fontSize: 15, color: "#4A4D55" }}>
              {np
                ? "Manage your profile and find givers. Nonprofits never see a giver's name or rules."
                : "Set your rules and let your agent work inside them. Your mandate stays private."}
            </p>
          </div>
          <div role="group" aria-label="Account type" className="seg" style={{ width: "100%" }}>
            <span aria-hidden="true" className={`seg-thumb ${np ? "thumb-l" : "thumb-r"}`} />
            <button type="button" className="press" aria-pressed={np} onClick={() => setRole("np")}>
              I'm a nonprofit
            </button>
            <button type="button" className="press" aria-pressed={!np} onClick={() => setRole("giver")}>
              I'm a giver
            </button>
          </div>
          <ul key={role} className="fadein signin-accounts">
            {accounts.map((a) => (
              <li key={a.key}>
                <a href={a.to} className="press signin-account">
                  <span
                    aria-hidden="true"
                    className="avatar"
                    style={np ? { background: "#F1E9DD", color: "#6B4A1F" } : { background: "#E9E7FB", color: "#3B36A8" }}
                  >
                    {initials(a.name)}
                  </span>
                  <span className="stack" style={{ flex: "1 1 auto", minWidth: 0, gap: 2 }}>
                    <span style={{ fontSize: 15, fontWeight: 600 }}>{a.name}</span>
                    <span style={{ fontSize: 13, color: "#55585F" }}>{a.note}</span>
                  </span>
                  <Icon name="chevronRight" size={18} strokeWidth={2} />
                </a>
              </li>
            ))}
          </ul>
          <a href={href({ area: "signup", role: np ? "nonprofit" : "giver" })} className="btn btn-secondary signin-new">
            <Icon name="plus" />
            {np ? "Sign up as a nonprofit" : "Sign up as a giver"}
          </a>
          <p className="hint" style={{ margin: 0 }}>
            No passwords: this demo has no real sign-in.
          </p>
        </div>
        <nav aria-label="Demo tools" className="row" style={{ justifyContent: "center", gap: "8px 20px", fontSize: 14 }}>
          <span className="lbl" style={{ fontSize: 11 }}>
            Demo tools
          </span>
          <a href={href({ area: "ledger" })} style={{ fontWeight: 600 }}>
            Open the audit ledger
          </a>
          <a href={href({ area: "attack" })} style={{ fontWeight: 600 }}>
            Protection off / on
          </a>
        </nav>
      </section>
    </div>
  );
}
