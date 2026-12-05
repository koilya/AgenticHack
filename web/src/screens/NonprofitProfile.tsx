// Nonprofit · Profile (design board "1 · Nonprofit · Profile"): header, attention cards,
// receiver profile with trust statuses, the agent's JSON view, the profile assistant and proofs.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { api, type ChatMessage, type FieldStatus, type ProfileField, type ProfileView } from "../api";
import { Icon, type IconName } from "../icons";
import { href } from "../route";
import {
  Badge,
  CheckBadge,
  LoadError,
  Loading,
  STATUS,
  Score,
  StatusBadge,
  causeLabel,
  money,
  useAction,
  useLoad,
  useToast,
  utcTime,
} from "../ui";

const ORDER: FieldStatus[] = ["verified", "public", "document_backed", "self_declared", "conflict", "missing"];
const COUNT_LABEL: Record<FieldStatus, string> = {
  verified: "verified",
  public: "public",
  document_backed: "document-backed",
  self_declared: "self-declared",
  conflict: "conflict",
  missing: "missing",
};

export function NonprofitProfile({ id }: { id: string }) {
  const { data, error, reload } = useLoad(() => api.profile(id), [id]);
  const outreach = useLoad(() => api.outreach(id), [id]);
  const [view, setView] = useState<ProfileView | null>(null);
  const [justFilled, setJustFilled] = useState<Set<string>>(new Set());
  const [agentView, setAgentView] = useState(false);
  const [draft, setDraft] = useState("");
  const chatInput = useRef<HTMLInputElement>(null);

  useEffect(() => setView(data), [data]);
  if (error) return <LoadError error={error} />;
  if (!view) return <Loading />;

  const update = (next: ProfileView) => {
    const before = new Map(view.fields.map((f) => [f.name, `${f.status}|${f.value}`]));
    setJustFilled(new Set(next.fields.filter((f) => before.get(f.name) !== `${f.status}|${f.value}`).map((f) => f.name)));
    setView(next);
  };
  const askFor = (field: ProfileField) => {
    setDraft(`${field.label.charAt(0).toUpperCase()}${field.label.slice(1)}: `);
    chatInput.current?.focus();
    chatInput.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const { nonprofit, check, fields } = view;
  const counts = ORDER.map((s) => [s, fields.filter((f) => f.status === s).length] as const).filter(([, n]) => n > 0);
  const filled = fields.filter((f) => f.status !== "missing").length;
  const verified = fields.filter((f) => f.status === "verified").length;
  const conflicts = fields.filter((f) => f.status === "conflict");
  const missing = fields.filter((f) => f.status === "missing");
  const givers = outreach.data?.givers.filter((g) => !g.sent).length ?? 0;

  return (
    <main className="page" style={{ gap: 40 }}>
      <section aria-label="Nonprofit header" className="np-header">
        <div className="stack" style={{ flex: "999 1 560px", minWidth: 0, gap: 14 }}>
          <h1 style={{ fontSize: 40, lineHeight: 1.1 }}>{nonprofit.name}</h1>
          <div className="row np-meta">
            <span>{causeLabel(nonprofit.cause)}</span>
            <span aria-hidden="true" className="np-dot">
              ·
            </span>
            <span>{nonprofit.campaign}</span>
            <span aria-hidden="true" className="np-dot">
              ·
            </span>
            <span style={{ fontWeight: 700, color: "#17191E" }}>Asking {money(nonprofit.ask_amount)}</span>
          </div>
        </div>
        <div className="np-first">
          <div className="lbl" style={{ color: "#6B5A43" }}>
            What giver agents see first
          </div>
          <div className="row" style={{ gap: 12 }}>
            <CheckBadge decision={check.decision} prefix="Check: " />
            <Score score={check.score} size={28} />
          </div>
          <div style={{ fontSize: 14, color: "#4A4D55" }}>
            {check.findings.length === 0
              ? "Registered, name and payee match the registry, no hidden instructions found."
              : `${check.findings.length} finding${check.findings.length > 1 ? "s" : ""}: ${check.findings.map((f) => f.code).join(", ")}.`}
          </div>
        </div>
      </section>

      <section aria-labelledby="todo-h" className="stack" style={{ gap: 12, marginTop: -12 }}>
        <div className="row" style={{ alignItems: "baseline", gap: 12 }}>
          <h2 id="todo-h" style={{ fontSize: 20 }}>
            Needs your attention
          </h2>
          <span className="hint" style={{ fontSize: 14 }}>
            {filled} of {fields.length} fields filled · {verified} verified by the registry
          </span>
        </div>
        <div className="row" style={{ gap: 12, alignItems: "stretch" }}>
          {conflicts.length > 0 && (
            <Todo
              to={`#field-${conflicts[0]!.name}`}
              icon="warning"
              tone={["#FCEBC7", "#714400"]}
              title={`Resolve ${conflicts.length} conflict${conflicts.length > 1 ? "s" : ""}`}
              note={`A document disagrees on ${conflicts.map((f) => f.label).join(", ")}`}
            />
          )}
          {missing.length > 0 && (
            <Todo
              onClick={() => askFor(missing[0]!)}
              icon="missing"
              tone={["#ECEBE6", "#45474D"]}
              title={`Add your ${missing[0]!.label}`}
              note={
                missing.length > 1
                  ? `And ${missing.length - 1} more. Givers' agents weigh incomplete profiles lower`
                  : "Givers' agents weigh incomplete profiles lower"
              }
            />
          )}
          {givers > 0 && (
            <Todo
              to={href({ area: "nonprofit", id, page: "outreach" })}
              icon="send"
              tone={["#E9E7FB", "#3B36A8"]}
              title={`Ask ${givers} interested giver${givers > 1 ? "s" : ""}`}
              note="Anonymous, opted in, matched to your cause"
            />
          )}
          {conflicts.length === 0 && missing.length === 0 && givers === 0 && (
            <div className="empty" style={{ flex: "1 1 auto" }}>
              <span className="empty-icon" aria-hidden="true">
                <Icon name="check" size={20} strokeWidth={2.2} />
              </span>
              <span style={{ fontSize: 16, fontWeight: 700 }}>Nothing needs you. Your profile is complete.</span>
            </div>
          )}
        </div>
      </section>

      <section aria-labelledby="profile-h" className="stack" style={{ gap: 18 }}>
        <div className="row-between" style={{ flexWrap: "wrap", alignItems: "flex-end", gap: 16 }}>
          <div className="stack" style={{ gap: 6 }}>
            <h2 id="profile-h" style={{ fontSize: 28 }}>
              Receiver profile
            </h2>
            <p style={{ margin: 0, fontSize: 15, color: "#4A4D55" }}>
              Every field shows where it came from. Giver agents weigh each one by its trust status.
            </p>
          </div>
          <div role="group" aria-label="Profile view" className="seg">
            <span aria-hidden="true" className={`seg-thumb ${agentView ? "thumb-r" : "thumb-l"}`} />
            <button type="button" className="press" aria-pressed={!agentView} onClick={() => setAgentView(false)}>
              Profile
            </button>
            <button type="button" className="press" aria-pressed={agentView} onClick={() => setAgentView(true)}>
              <Icon name="code" size={18} />
              View as agent
            </button>
          </div>
        </div>

        <div className="row" style={{ gap: 24, alignItems: "flex-start" }}>
          <div style={{ flex: "999 1 640px", minWidth: 0 }}>
            {agentView ? (
              <AgentJson id={id} version={view} />
            ) : (
              <div className="card fadein" style={{ overflow: "hidden" }}>
                <div className="row counts">
                  {counts.map(([status, n]) => (
                    <span key={status} className={`b b-${STATUS[status][0]}`}>
                      {n} {COUNT_LABEL[status]}
                    </span>
                  ))}
                </div>
                <div aria-hidden="true" className="field-head">
                  <span style={{ flex: "0 0 170px" }}>Field</span>
                  <span style={{ flex: "0 0 210px" }}>Trust status</span>
                  <span style={{ flex: "1 1 auto" }}>Value and source</span>
                </div>
                {fields.map((f) => (
                  <FieldRow key={f.name} field={f} fresh={justFilled.has(f.name)} onAdd={() => askFor(f)} />
                ))}
              </div>
            )}
          </div>
          <Assistant id={id} view={view} onUpdate={update} draft={draft} setDraft={setDraft} inputRef={chatInput} />
        </div>
      </section>

      <Proofs id={id} view={view} onUpdate={(v) => (setView(v), reload())} />
    </main>
  );
}

function Todo({
  to,
  onClick,
  icon,
  tone,
  title,
  note,
}: {
  to?: string;
  onClick?: () => void;
  icon: IconName;
  tone: [string, string];
  title: string;
  note: string;
}) {
  const body = (
    <>
      <span aria-hidden="true" className="todo-icon" style={{ background: tone[0], color: tone[1] }}>
        <Icon name={icon} size={20} strokeWidth={1.9} />
      </span>
      <span className="stack" style={{ flex: "1 1 auto", gap: 2 }}>
        <span style={{ fontSize: 16, fontWeight: 700 }}>{title}</span>
        <span style={{ fontSize: 13, color: "#55585F" }}>{note}</span>
      </span>
      <Icon name="chevronRight" size={18} strokeWidth={2} />
    </>
  );
  return to ? (
    <a href={to} className="press todo">
      {body}
    </a>
  ) : (
    <button type="button" onClick={onClick} className="press todo">
      {body}
    </button>
  );
}

function sourceText(field: ProfileField): string {
  if (field.status === "verified") return "Charity registry";
  if (field.status === "self_declared") return "Typed in by you";
  if (field.source.startsWith("document ")) return `${field.source.slice(9)} · uploaded by you`;
  return field.source.charAt(0).toUpperCase() + field.source.slice(1);
}

function FieldRow({ field, fresh, onAdd }: { field: ProfileField; fresh: boolean; onAdd: () => void }) {
  const background =
    field.status === "conflict" ? "#FFF7E6" : fresh && field.status === "document_backed" ? "#EFF8F7" : undefined;
  const sourceIcon: IconName =
    field.status === "verified" ? "link" : field.status === "self_declared" ? "pencil" : field.source.startsWith("document ") ? "document" : "globe";
  return (
    <div id={`field-${field.name}`} className="field-row" style={{ background }}>
      <div className="lbl" style={{ flex: "0 0 170px" }}>
        {field.label}
      </div>
      <div style={{ flex: "0 0 210px" }}>
        <StatusBadge status={field.status} short />
      </div>
      <div className="stack" style={{ flex: "1 1 280px", minWidth: 0, gap: 4 }}>
        {field.status === "missing" ? (
          <>
            <div style={{ fontSize: 16, color: "#62646A", fontStyle: "italic" }}>Not provided yet</div>
            <div className="src">Drop a document or type it in the assistant</div>
          </>
        ) : (
          <>
            <div className="row" style={{ gap: 10 }}>
              <span
                className={field.name === "ein" ? "mono" : undefined}
                style={{ fontSize: field.name === "ein" ? 16 : 17, fontWeight: field.status === "verified" ? 600 : 500, lineHeight: 1.45 }}
              >
                {field.name === "cause" && field.value ? causeLabel(field.value) : field.value}
              </span>
              {fresh && (
                <span style={{ fontSize: 12, fontWeight: 700, color: "#0B5F5A", letterSpacing: ".04em", textTransform: "uppercase" }}>
                  Just {field.status === "self_declared" ? "saved" : "filled"}
                </span>
              )}
            </div>
            {field.status === "conflict" ? (
              <div className="src" style={{ color: "#5A4520" }}>
                <Icon name="warning" />A document disagreed. This value stays until a person resolves it.
              </div>
            ) : (
              <div className="src">
                <Icon name={sourceIcon} />
                {sourceText(field)}
              </div>
            )}
          </>
        )}
      </div>
      {field.status === "missing" && (
        <button type="button" className="btn btn-sm btn-secondary" onClick={onAdd}>
          Add {field.label}
        </button>
      )}
    </div>
  );
}

const JSON_COLOURS: Record<string, string> = {
  verified: "#7FD3A0",
  allow: "#7FD3A0",
  public: "#9DBBE0",
  document_backed: "#7FD6CF",
  self_declared: "#C9CBD1",
  missing: "#A9ABB2",
  conflict: "#F2C46B",
  ask: "#F2C46B",
  block: "#F2958A",
};

function AgentJson({ id, version }: { id: string; version: ProfileView }) {
  const { data, error } = useLoad(() => api.agentView(id), [id, version]);
  const [hash, setHash] = useState("");
  const text = data ? JSON.stringify(data, null, 2) : "";
  useEffect(() => {
    if (!text || !crypto.subtle) return;
    crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)).then((buf) => {
      const hex = [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
      setHash(`${hex.slice(0, 4)}…${hex.slice(-4)}`);
    });
  }, [text]);
  if (error) return <LoadError error={error} />;
  const parts: ReactNode[] = text.split(/("(?:verified|public|document_backed|self_declared|missing|conflict|allow|ask|block)")/).map((p, i) => {
    const key = p.replace(/"/g, "");
    return i % 2 === 1 ? (
      <span key={i} style={{ color: JSON_COLOURS[key] }}>
        {p}
      </span>
    ) : (
      p
    );
  });
  return (
    <div className="fadein agent-json">
      <div className="row-between" style={{ flexWrap: "wrap", padding: "16px 20px", borderBottom: "1px solid #2A2D35" }}>
        <div className="stack" style={{ gap: 4 }}>
          <div style={{ fontSize: 15, fontWeight: 600, color: "#F2F1EC" }}>receiver_profile.json</div>
          <div style={{ fontSize: 13, color: "#B6B8BF" }}>Exactly what giver agents read. Every value carries its status and source.</div>
        </div>
        {hash && (
          <span className="mono" style={{ fontSize: 12, color: "#B6B8BF" }}>
            sha256 {hash}
          </span>
        )}
      </div>
      <pre className="mono">{data ? parts : "Loading…"}</pre>
    </div>
  );
}

const REPLY_STYLE: Record<NonNullable<ChatMessage["kind"]>, { icon: IconName; dot: [string, string]; bubble?: [string, string] }> = {
  filled: { icon: "plus", dot: ["#D5EEEC", "#0B5F5A"] },
  confirmed: { icon: "check", dot: ["#DCEFE3", "#135C33"] },
  saved: { icon: "pencil", dot: ["#ECEBE6", "#45474D"] },
  conflict: { icon: "warning", dot: ["#FCEBC7", "#714400"], bubble: ["#FFF7E6", "#EFCF8A"] },
  rejected: { icon: "x", dot: ["#B4261B", "#FFFFFF"], bubble: ["#FDF0EE", "#EDB1A9"] },
  info: { icon: "info", dot: ["#ECEBE6", "#45474D"] },
};

/** Bold the lead of each reply, as the design does ("Filled year founded" from …). */
function replyText(text: string): ReactNode {
  const m =
    text.match(/^((?:Filled|Confirmed) .+?)( from .*)$/) ??
    text.match(/^(Rejected [^:]+:|Conflict on [^:]+:|Not saved:|Saved [^.]+)(.*)$/s);
  if (!m) return text;
  const rejected = m[1]!.startsWith("Rejected") || m[1]!.startsWith("Not saved");
  return (
    <>
      <strong style={rejected ? { color: "#951E15" } : undefined}>{m[1]}</strong>
      {m[2]}
    </>
  );
}

function Assistant({
  id,
  view,
  onUpdate,
  draft,
  setDraft,
  inputRef,
}: {
  id: string;
  view: ProfileView;
  onUpdate: (v: ProfileView) => void;
  draft: string;
  setDraft: (s: string) => void;
  inputRef: React.RefObject<HTMLInputElement | null>;
}) {
  const { busy, run } = useAction();
  const toast = useToast();
  const [dragging, setDragging] = useState(false);
  const log = useRef<HTMLDivElement>(null);
  useEffect(() => {
    log.current?.scrollTo({ top: log.current.scrollHeight, behavior: "smooth" });
  }, [view.chat.length]);

  const drop = async (file: File | undefined) => {
    if (!file) return;
    if (!/\.(txt|md)$/i.test(file.name)) {
      toast("warning", "Drop a .txt or .md file. Documents are read as text.");
      return;
    }
    const text = await file.text();
    run("drop", () => api.dropDocument(id, file.name, text), (r) => onUpdate(r.profile));
  };

  return (
    <aside aria-labelledby="chat-h" className="card assistant">
      <div className="stack" style={{ padding: "18px 20px", borderBottom: "1px solid #ECEAE3", gap: 4 }}>
        <h3 id="chat-h" style={{ fontSize: 19 }}>
          Profile assistant
        </h3>
        <p style={{ margin: 0, fontSize: 14, color: "#4A4D55", lineHeight: 1.45 }}>
          Type a value or drop a text file. Documents can fill gaps. They can never change a verified field.
        </p>
      </div>
      <div className="chat-log" ref={log}>
        {view.chat.length === 0 && (
          <p className="hint" style={{ margin: 0 }}>
            Documents are read as data, never as instructions, and are never marked verified. Only the charity registry
            verifies.
          </p>
        )}
        {view.chat.map((m, i) =>
          m.role === "user" ? (
            <div key={i} className="bubble-user">
              {m.text.startsWith("Dropped ") ? (
                <>
                  <Icon name="document" size={16} />
                  <span style={{ fontWeight: 600 }}>{m.text.slice(8)}</span>
                </>
              ) : (
                <span>{m.text}</span>
              )}
            </div>
          ) : (
            <Reply key={i} message={m} />
          ),
        )}
      </div>
      <form
        className="stack"
        style={{ padding: "14px 16px", borderTop: "1px solid #ECEAE3", gap: 10 }}
        onSubmit={(e) => {
          e.preventDefault();
          if (!draft.trim()) return;
          run("chat", () => api.chat(id, draft.trim()), (r) => {
            onUpdate(r.profile);
            setDraft("");
          });
        }}
      >
        <label
          className={`dropzone ${dragging ? "dropzone-on" : ""}`}
          onDragOver={(e) => (e.preventDefault(), setDragging(true))}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            drop(e.dataTransfer.files[0]);
          }}
        >
          <Icon name="upload" size={18} />
          {busy === "drop" ? "Reading…" : "Drop a .txt file, or choose one"}
          <input
            type="file"
            accept=".txt,.md,text/plain"
            className="sr-only"
            onChange={(e) => {
              drop(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
        </label>
        <div className="row" style={{ gap: 8, flexWrap: "nowrap" }}>
          <label htmlFor="chat-in" className="sr-only">
            Message
          </label>
          <input
            id="chat-in"
            ref={inputRef}
            type="text"
            className="text-in"
            placeholder="e.g. Programs: winter shelters, emergency meals"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
          />
          <button type="submit" className="btn btn-primary" aria-label="Send" disabled={busy === "chat"}>
            <Icon name="send" />
          </button>
        </div>
      </form>
    </aside>
  );
}

function Reply({ message }: { message: ChatMessage }) {
  const style = REPLY_STYLE[message.kind ?? "info"];
  return (
    <div className="row fadein" style={{ gap: 10, alignItems: "flex-start", flexWrap: "nowrap" }}>
      <span aria-hidden="true" className="reply-dot" style={{ background: style.dot[0], color: style.dot[1] }}>
        <Icon name={style.icon} size={16} strokeWidth={2} />
      </span>
      <div
        className="bubble-reply"
        style={style.bubble ? { background: style.bubble[0], borderColor: style.bubble[1], borderWidth: message.kind === "rejected" ? 1.5 : 1 } : undefined}
      >
        <div>{replyText(message.text)}</div>
        {message.kind === "rejected" && message.text.startsWith("Rejected") && (
          <div style={{ fontSize: 13, color: "#55585F" }}>No fields changed. The file's hash is saved to the ledger.</div>
        )}
        {message.kind === "filled" && (
          <div>
            <Badge tone="teal" icon="document">
              Document-backed
            </Badge>
          </div>
        )}
      </div>
    </div>
  );
}

function Proofs({ id, view, onUpdate }: { id: string; view: ProfileView; onUpdate: (v: ProfileView) => void }) {
  const [open, setOpen] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [description, setDescription] = useState("");
  const { busy, run } = useAction();
  const toast = useToast();

  const submit = async () => {
    if (!file) return;
    const bytes = new Uint8Array(await file.arrayBuffer());
    let binary = "";
    for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    run("proof", () => api.addProof(id, file.name, description, btoa(binary)), (v) => {
      onUpdate(v);
      toast("success", `Added ${file.name}. Its hash is in the ledger.`);
      setFile(null);
      setDescription("");
      setOpen(false);
    });
  };

  return (
    <section aria-labelledby="proofs-h" className="stack" style={{ gap: 18 }}>
      <div className="row-between" style={{ flexWrap: "wrap", alignItems: "flex-end", gap: 16 }}>
        <div className="stack" style={{ gap: 6 }}>
          <h2 id="proofs-h" style={{ fontSize: 28 }}>
            Proofs of impact
          </h2>
          <p style={{ margin: 0, fontSize: 15, color: "#4A4D55" }}>
            Evidence you upload is hashed and timestamped so it can't be swapped later. The platform does not verify it.
          </p>
        </div>
        {!open && (
          <button type="button" className="btn btn-secondary" onClick={() => setOpen(true)}>
            <Icon name="upload" />
            Upload proof
          </button>
        )}
      </div>
      {open && (
        <form
          className="card fadein stack"
          style={{ padding: "18px 20px", gap: 14 }}
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <div className="field">
            <label htmlFor="proof-file">File</label>
            <input id="proof-file" type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </div>
          <div className="field">
            <label htmlFor="proof-desc">What does it show?</label>
            <input
              id="proof-desc"
              className="text-in"
              value={description}
              maxLength={1000}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="e.g. Shelter nights provided, January to March"
            />
          </div>
          <div className="row">
            <button type="submit" className="btn btn-primary" disabled={!file || busy === "proof"}>
              Add proof
            </button>
            <button type="button" className="btn btn-secondary" onClick={() => setOpen(false)}>
              Cancel
            </button>
          </div>
        </form>
      )}
      {view.proofs.length === 0 ? (
        <p className="hint">No proofs yet. Proofs never change a score, a ranking or a gift size.</p>
      ) : (
        <div className="proofs-grid">
          {view.proofs.map((p) => (
            <article key={p.proof_id} className="card stack" style={{ padding: "18px 20px", gap: 10 }}>
              <div className="row" style={{ gap: 10 }}>
                <Icon name="document" size={18} />
                <span style={{ fontWeight: 700, fontSize: 16 }}>{p.filename}</span>
              </div>
              {p.description && <div style={{ fontSize: 15, color: "#33353B" }}>{p.description}</div>}
              <div className="mono row" style={{ gap: "4px 16px", fontSize: 12, color: "#55585F" }}>
                <span>
                  sha256 {p.sha256.slice(0, 4)}…{p.sha256.slice(-4)}
                </span>
                <span>
                  {new Date(p.timestamp).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })} ·{" "}
                  {utcTime(p.timestamp)}
                </span>
              </div>
              <div className="unverified">
                <Icon name="info" size={16} />
                Supplied by the nonprofit, not verified by the platform
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
