// App shell: routes, top bar, account switcher. Each area keeps to its own data:
// nonprofit screens never list givers, giver screens never list other givers' details.
import { useCallback, useEffect, useState } from "react";
import { api, type Giver, type Nonprofit, type Settings } from "./api";
import { href, useRoute, type Route } from "./route";
import { GiverScreen } from "./screens/Giver";
import { NonprofitOutreach } from "./screens/NonprofitOutreach";
import { NonprofitProfile } from "./screens/NonprofitProfile";
import { Tabs, TopBar, useToast, type Account } from "./ui";

export function App() {
  const route = useRoute();
  const toast = useToast();
  const [settings, setSettings] = useState<Settings | null>(null);
  const [givers, setGivers] = useState<Giver[]>([]);
  const [nonprofits, setNonprofits] = useState<Nonprofit[]>([]);

  useEffect(() => {
    api.settings().then(setSettings, () => setSettings(null));
    api.givers().then(setGivers, () => {});
    api.nonprofits().then(setNonprofits, () => {});
  }, []);

  const setProtection = useCallback(
    (on: boolean) =>
      api.setProtection(on).then(
        (r) => {
          setSettings((s) => (s ? { ...s, protection: r.protection } : s));
          toast(r.protection ? "success" : "warning", r.protection ? "Protection is on." : "Protection is off: the naive agent pays with no checks.");
        },
        (e: Error) => toast("error", e.message),
      ),
    [toast],
  );

  const audit: Account & { route: Route } = { kind: "audit", name: "Audit view", route: { area: "ledger" } };
  const attack: Account & { route: Route } = { kind: "audit", name: "Attack demo", route: { area: "attack" } };
  let account: Account | null = null;
  let switchTo: { label: string; accounts: (Account & { route: Route })[] }[] = [];
  let nav = null;

  if (route.area === "giver") {
    const me = givers.find((g) => g.id === route.id);
    account = { kind: "giver", id: route.id, name: me?.name ?? route.id };
    switchTo = [
      {
        label: "Switch giver",
        accounts: givers
          .filter((g) => g.id !== route.id)
          .map((g) => ({ kind: "giver" as const, id: g.id, name: g.name, route: { area: "giver" as const, id: g.id } })),
      },
      { label: "Demo tools", accounts: [attack, audit] },
    ];
  } else if (route.area === "nonprofit") {
    const me = nonprofits.find((n) => n.id === route.id);
    account = { kind: "nonprofit", id: route.id, name: me?.name ?? route.id, note: me?.domain };
    switchTo = [
      {
        label: "Switch nonprofit",
        accounts: nonprofits
          .filter((n) => n.id !== route.id)
          .map((n) => ({
            kind: "nonprofit" as const,
            id: n.id,
            name: n.name,
            route: { area: "nonprofit" as const, id: n.id, page: route.page },
          })),
      },
    ];
    nav = (
      <Tabs
        tabs={[
          { label: "Profile", route: { ...route, page: "profile" }, on: route.page === "profile" },
          { label: "Outreach", route: { ...route, page: "outreach" }, on: route.page === "outreach" },
        ]}
      />
    );
  } else if (route.area === "ledger" || route.area === "attack") {
    account = route.area === "ledger" ? audit : attack;
    switchTo = [{ label: "Demo tools", accounts: route.area === "ledger" ? [attack] : [audit] }];
  }

  return (
    <div style={{ minHeight: "100vh", background: "#F6F5F1" }}>
      <TopBar route={route} settings={settings} onProtection={setProtection} account={account} switchTo={switchTo} nav={nav} />
      {settings && !settings.gate_secret_set && (
        <div className="page" style={{ paddingBottom: 0 }}>
          <div className="toast toast-error" style={{ boxShadow: "none" }}>
            <span>GATE_SECRET is not set, so nothing can be signed. Start the API with uv run --env-file .env.</span>
          </div>
        </div>
      )}
      <Screen route={route} givers={givers} nonprofits={nonprofits} />
    </div>
  );
}

function Screen({ route, givers, nonprofits }: { route: Route; givers: Giver[]; nonprofits: Nonprofit[] }) {
  switch (route.area) {
    case "giver":
      return <GiverScreen key={route.id} id={route.id} />;
    case "nonprofit":
      return route.page === "outreach" ? (
        <NonprofitOutreach key={route.id} id={route.id} />
      ) : (
        <NonprofitProfile key={route.id} id={route.id} />
      );
    case "attack":
    case "ledger":
      return (
        <main className="page">
          <p className="hint">This screen arrives in the next stage.</p>
        </main>
      );
    default:
      return (
        <main className="page">
          <h1 style={{ fontSize: 40 }}>Choose who you are</h1>
          <div className="cards-grid">
            <section className="card stack" style={{ padding: 22 }}>
              <span className="lbl">Givers</span>
              {givers.map((g) => (
                <a key={g.id} className="mi" href={href({ area: "giver", id: g.id })}>
                  {g.name}
                </a>
              ))}
            </section>
            <section className="card stack" style={{ padding: 22 }}>
              <span className="lbl">Nonprofits</span>
              {nonprofits.map((n) => (
                <a key={n.id} className="mi" href={href({ area: "nonprofit", id: n.id, page: "profile" })}>
                  {n.name}
                </a>
              ))}
            </section>
          </div>
        </main>
      );
  }
}
