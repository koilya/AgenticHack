// Nonprofit · Events (stage S6): an agent that searches for upcoming events in a chosen scope
// (city, country or worldwide), reads each event's own page for its organisations and named
// speakers, and ranks which ones someone from the nonprofit should attend. Attendees are never
// listed; speakers appear only as the event's page names them.
import { useEffect, useState } from "react";
import { api, type EventScope, type EventsView } from "../api";
import { Icon } from "../icons";
import { Badge, LoadError, Loading, RunSteps, useAction, useLoad, usePollWhileRunning } from "../ui";

const SCOPES: { key: EventScope; label: string }[] = [
  { key: "city", label: "City" },
  { key: "country", label: "Country" },
  { key: "worldwide", label: "Worldwide" },
];

const FORMAT_LABEL = { in_person: "In person", online: "Online", hybrid: "Hybrid" } as const;
const ROLE_LABEL = { host: "Host", sponsor: "Sponsor", speaker_org: "Speaking", partner: "Partner" } as const;

function day(iso: string, withYear: boolean) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    ...(withYear ? { year: "numeric" } : {}),
  });
}

function dates(start: string | null, end: string | null) {
  if (!start) return "Date not announced";
  if (!end || end === start) return day(start, true);
  return `${day(start, false)} – ${day(end, true)}`;
}

export function NonprofitEvents({ id }: { id: string }) {
  const { data, error, reload } = useLoad(() => api.events(id), [id]);
  const { busy, run } = useAction();
  const [scope, setScope] = useState<EventScope>("city");
  const [places, setPlaces] = useState<Record<"city" | "country", string>>({ city: "", country: "" });
  const running = data?.status === "running";
  usePollWhileRunning(running, reload, data);

  // Start from the last run's scope and place, or the profile's location.
  const loaded = data !== null;
  useEffect(() => {
    if (!data) return;
    setPlaces({
      city: (data.scope === "city" && data.place) || data.defaults.city || "",
      country: (data.scope === "country" && data.place) || data.defaults.country || "",
    });
    if (data.scope) setScope(data.scope);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loaded]);

  if (error) return <LoadError error={error} />;
  if (!data) return <Loading />;

  const started = data.status === "done" || data.status === "failed";
  const place = scope === "worldwide" ? null : places[scope].trim();
  const thumb = { city: "thumb-1", country: "thumb-2", worldwide: "thumb-3" }[scope];

  return (
    <main className="page" style={{ gap: 32 }}>
      <section aria-labelledby="events-h" className="stack" style={{ gap: 18 }}>
        <div className="stack" style={{ gap: 8 }}>
          <h1 id="events-h" style={{ fontSize: 40, lineHeight: 1.1 }}>
            Events
          </h1>
          <p style={{ margin: 0, fontSize: 16, color: "#4A4D55", maxWidth: 760 }}>
            An agent searches for upcoming conferences and convenings for your cause, reads each event's own page, and
            suggests where someone from your team should go. Speakers are named only as the event's page lists them.
            Attendees are never listed.
          </p>
        </div>

        <div className="card stack" style={{ padding: 22, gap: 16 }}>
          <div className="row" style={{ gap: 16, flexWrap: "wrap", alignItems: "flex-end" }}>
            <div className="field">
              <span className="lbl">Where</span>
              <div role="group" aria-label="Search scope" className="seg seg-3">
                <span aria-hidden="true" className={`seg-thumb ${thumb}`} />
                {SCOPES.map((s) => (
                  <button
                    key={s.key}
                    type="button"
                    className="press"
                    aria-pressed={scope === s.key}
                    onClick={() => setScope(s.key)}
                  >
                    {s.label}
                  </button>
                ))}
              </div>
            </div>
            {scope !== "worldwide" && (
              <div className="field" style={{ flex: "1 1 260px", maxWidth: 420 }}>
                <label htmlFor="event-place">{scope === "city" ? "City" : "Country"}</label>
                <div className="inp">
                  <input
                    id="event-place"
                    value={places[scope]}
                    maxLength={80}
                    placeholder={scope === "city" ? "e.g. Paradise, California" : "e.g. United States"}
                    onChange={(e) => setPlaces((p) => ({ ...p, [scope]: e.target.value }))}
                  />
                </div>
              </div>
            )}
            {data.live_search && (
              <button
                type="button"
                className="btn btn-primary"
                disabled={running || busy === "find" || (scope !== "worldwide" && !place)}
                onClick={() => run("find", () => api.findEvents(id, scope, place), reload)}
              >
                <Icon name={started ? "switch" : "globe"} />
                {running ? "Searching…" : started ? "Search again" : "Find events"}
              </button>
            )}
          </div>

          {data.status === "off" && (
            <p className="hint" style={{ margin: 0 }}>
              Live search is off. Set <span className="mono">LIVE_SEARCH=on</span> in{" "}
              <span className="mono">.env</span> and restart the server to search for events.
            </p>
          )}
          {data.scope && (data.status === "running" || started) && (
            <span style={{ fontSize: 14, color: "#55585F" }}>
              Last search: {data.scope === "worldwide" ? "worldwide" : `${data.scope} · ${data.place}`}
            </span>
          )}
          <RunSteps steps={data.steps} />
          {data.error && (
            <p className="hint" style={{ margin: 0, color: "#B4261B" }}>
              {data.error}
            </p>
          )}
        </div>

        {data.status === "done" && data.events.length === 0 && (
          <div className="card" style={{ padding: 20 }}>
            <span className="hint">
              No upcoming events for your cause turned up in this search. Try a wider scope.
            </span>
          </div>
        )}

        {data.events.map((e) => (
          <EventCard key={e.url} event={e} />
        ))}

        {data.events.length > 0 && (
          <span style={{ fontSize: 13, color: "#55585F" }}>
            Fit score: 2 for your cause, 3 for each of your funders there (from Find funders on Outreach), 1 for each
            other funding organisation, 1 if it starts within six months.
          </span>
        )}
      </section>
    </main>
  );
}

function EventCard({ event: e }: { event: EventsView["events"][number] }) {
  return (
    <article className="card stack fadein" style={{ padding: 22, gap: 14 }}>
      <div className="row" style={{ gap: 14, flexWrap: "nowrap", alignItems: "flex-start" }}>
        <span className={`rank ${e.rank === 1 ? "rank-1" : ""}`}>{e.rank}</span>
        <div className="stack" style={{ flex: "1 1 auto", minWidth: 0, gap: 6 }}>
          <a href={e.url} target="_blank" rel="noopener noreferrer" style={{ fontSize: 20, fontWeight: 700 }}>
            {e.name}
          </a>
          <div style={{ fontSize: 15, color: "#3D3F45" }}>
            {dates(e.start_date, e.end_date)}
            {e.place && ` · ${e.place}`}
            {e.format && ` · ${FORMAT_LABEL[e.format]}`}
          </div>
          <div className="row" style={{ gap: 8 }}>
            {e.funders_present.length > 0 && (
              <Badge tone="green" icon="check">
                {e.funders_present.length === 1 ? "1 of your funders" : `${e.funders_present.length} of your funders`}
              </Badge>
            )}
            <Badge tone="self" icon="globe">
              Found on the web · not verified
            </Badge>
          </div>
        </div>
        <div style={{ textAlign: "right" }}>
          <div className="num" style={{ font: "700 26px/1 'Space Grotesk', sans-serif" }}>
            {e.score}
          </div>
          <div className="lbl" style={{ fontSize: 11 }}>
            Fit score
          </div>
        </div>
      </div>

      {e.why_attend && <p style={{ margin: 0, fontSize: 16 }}>{e.why_attend}</p>}

      <ul className="reasons">
        {e.reasons.map((r) => (
          <li key={r}>
            <span style={{ fontSize: 15 }}>{r}</span>
          </li>
        ))}
      </ul>

      {e.speakers.length > 0 && (
        <div className="stack" style={{ gap: 6 }}>
          <span className="lbl">Speakers · as listed on the event's page</span>
          <ul className="stack" style={{ listStyle: "none", margin: 0, padding: 0, gap: 4 }}>
            {e.speakers.map((s) => (
              <li key={s.name} className="row" style={{ gap: 8, flexWrap: "nowrap", fontSize: 15 }}>
                <Icon name="person" size={16} style={{ flex: "none", color: "#55585F" }} />
                <span>
                  <strong>{s.name}</strong>
                  {[s.role, s.organisation].filter(Boolean).length > 0 && (
                    <span style={{ color: "#55585F" }}> · {[s.role, s.organisation].filter(Boolean).join(", ")}</span>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {e.organisations.length > 0 && (
        <div className="stack" style={{ gap: 6 }}>
          <span className="lbl">Organisations</span>
          <ul className="row" style={{ listStyle: "none", margin: 0, padding: 0, gap: 6, flexWrap: "wrap" }}>
            {e.organisations.map((o) => (
              <li key={o.name} className="b b-neutral">
                {o.name} · {ROLE_LABEL[o.role]}
              </li>
            ))}
          </ul>
        </div>
      )}

      {(e.audience.length > 0 || e.topics.length > 0) && (
        <div className="stack" style={{ gap: 4, fontSize: 14, color: "#3D3F45" }}>
          {e.audience.length > 0 && <span>Who it's for: {e.audience.join(", ")}</span>}
          {e.topics.length > 0 && <span>Topics: {e.topics.join(", ")}</span>}
        </div>
      )}

      <span className="src" style={{ fontSize: 13 }}>
        <Icon name="link" />
        Source:{" "}
        <a href={e.url} target="_blank" rel="noopener noreferrer">
          the event's page
        </a>
      </span>
    </article>
  );
}
