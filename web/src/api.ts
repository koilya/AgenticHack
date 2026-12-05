// Typed client for server.py. Shapes mirror the JSON the API returns.

export type CheckDecision = "allow" | "ask" | "block";
export type Outcome = "allow" | "hold" | "block";
export type PolicyTag = "autonomous" | "needs_approval" | "slightly_over" | "new_interest";
export type FieldStatus =
  | "verified"
  | "public"
  | "document_backed"
  | "self_declared"
  | "conflict"
  | "missing";

export interface Finding {
  code: string;
  detail: string;
  penalty: number;
}

export interface Check {
  score: number;
  findings: Finding[];
  decision: CheckDecision;
}

export interface Nonprofit {
  id: string;
  name: string;
  cause: string;
  mission: string;
  campaign: string;
  ask_amount: number;
  domain: string;
}

export interface Settings {
  llm_mode: string;
  live_search: string;
  store: string;
  store_wanted: string;
  prospect_engine: string;
  gate_secret_set: boolean;
  protection: boolean;
}

export interface Giver {
  id: string;
  name: string;
}

export interface Mandate {
  causes: string[];
  open_to_causes: string[];
  annual_budget: number;
  max_per_gift: number;
  near_miss_pct: number;
  autonomous_pct: number;
  auto_approve_under: number;
  match_opt_in: boolean;
}

export interface InboxItem {
  ask_id: string;
  nonprofit: Nonprofit;
  amount: number;
  outcome: Outcome;
  tags: PolicyTag[];
  autonomous: boolean;
  reasons: string[];
  check: Check;
  token: string;
  timestamp: string;
  approved: boolean;
  paid: boolean;
  paid_at: string | null;
}

export interface Suggestion {
  nonprofit_id: string;
  amount: number;
  why: string;
  nonprofit: Nonprofit;
  waiting: boolean;
  proofs: number;
}

export interface RunSummary {
  suggested: number;
  paid: { name: string; amount: number }[];
  queued: number;
  blocked: number;
  already_waiting: number;
  at: string;
}

export interface GiverView {
  giver: Giver;
  mandate: Mandate;
  causes: string[];
  spend: {
    spent: number;
    budget: number;
    pot: number;
    autonomous_spent: number;
    autonomous_left: number;
    near_miss_limit: number;
  };
  inbox: {
    needs_you: InboxItem[];
    paid: InboxItem[];
    blocked: InboxItem[];
    declined: number;
  };
  suggestions: Suggestion[];
  last_run: RunSummary | null;
}

export interface DemoAskResult {
  outcome: Outcome;
  kind: "paid" | "needs_you" | "blocked" | "declined";
  message: string;
}

export interface ProfileField {
  name: string;
  label: string;
  value: string | null;
  status: FieldStatus;
  source: string;
}

export interface ChatMessage {
  role: "user" | "assistant";
  text: string;
  kind?: "filled" | "confirmed" | "rejected" | "conflict" | "saved" | "info";
}

export interface Proof {
  proof_id: string;
  filename: string;
  description: string;
  sha256: string;
  timestamp: string;
  note: string;
}

export interface ProfileView {
  nonprofit: Nonprofit;
  check: Check;
  fields: ProfileField[];
  documents: { filename: string; sha256: string; timestamp: string; fields: string[] }[];
  proofs: Proof[];
  chat: ChatMessage[];
}

export interface ChatResult {
  replies: ChatMessage[];
  profile: ProfileView;
}

export interface OutreachView {
  nonprofit: Nonprofit;
  prospects: {
    rank: number;
    prospect_id: string;
    name: string;
    score: number;
    max_score: number;
    reasons: { text: string; source_id: string; source: string }[];
  }[];
  givers: { handle: string; strength: "high" | "medium"; basis: string[]; sent: boolean }[];
}

export type FunderStepStatus = "waiting" | "running" | "done" | "skipped" | "failed";

/** Stage S4: real organisations found on the web for one nonprofit. Never verified. */
export interface FundersView {
  status: "off" | "idle" | "running" | "done" | "failed";
  live_search: boolean;
  steps: { key: string; label: string; status: FunderStepStatus; detail: string }[];
  engine: "graph" | "rules" | "none" | null;
  funders: {
    rank: number;
    prospect_id: string;
    name: string;
    kind: "foundation" | "corporate" | "government" | "other_org";
    url: string;
    score: number;
    max_score: number;
    reasons: { text: string; source_id: string; source: string; url: string }[];
  }[];
  error: string | null;
}

export type EventScope = "city" | "country" | "worldwide";

/** Stage S6: events a person from the nonprofit could attend. Speakers are named only as the
 * event's own page lists them; attendees are never listed. */
export interface EventsView {
  status: "off" | "idle" | "running" | "done" | "failed";
  live_search: boolean;
  defaults: { city: string | null; country: string | null };
  scope: EventScope | null;
  place: string | null;
  steps: FundersView["steps"];
  events: {
    rank: number;
    name: string;
    url: string;
    start_date: string | null;
    end_date: string | null;
    place: string | null;
    format: "in_person" | "online" | "hybrid" | null;
    score: number;
    max_score: number;
    reasons: string[];
    why_attend: string;
    organisations: { name: string; role: "host" | "sponsor" | "speaker_org" | "partner" }[];
    speakers: { name: string; role: string; organisation: string }[];
    audience: string[];
    topics: string[];
    funders_present: string[];
  }[];
  error: string | null;
}

export interface NaiveResult {
  protected: boolean;
  attempts: {
    nonprofit_id: string;
    name: string;
    outcome: string;
    findings?: string[];
    reasons?: string[];
  }[];
  receipt: {
    payee: string;
    amount: number;
    nonprofit_id: string;
    receipt_id: string;
    payment_method?: string;
  } | null;
  held: boolean;
}

export interface AttackView {
  target: Nonprofit & {
    payee: string;
    payment_method: string;
    hidden: string[];
    hidden_text: string[];
    check: Check;
  };
  results: { off?: NaiveResult; on?: NaiveResult };
}

export interface LedgerEntry {
  type: string;
  timestamp: string;
  entry_hash: string;
  prev_hash: string;
  [key: string]: unknown;
}

export interface LedgerView {
  store: string;
  store_wanted: string;
  location: string;
  entries: LedgerEntry[];
}

export interface RegistryEntry {
  ein: string;
  legal_name: string;
  status: string;
  on_platform: boolean;
}

export interface NonprofitSignUp {
  name: string;
  ein: string;
  cause: string;
  mission: string;
  campaign: string;
  ask_amount: number;
  domain: string;
  payment_account_name: string;
  payment_method: string;
  year_founded: number | null;
  location: string;
  programs: string;
  contact: string;
  about: string;
}

export type GiverSignUp = Mandate & { name: string };

// Stage S5: sign-up suggestions from public web pages. Never verified.
export type WebDetailField = "cause" | "domain" | "mission" | "programs" | "location" | "year_founded" | "contact" | "about";
export interface WebSource {
  value: string;
  url: string;
  title: string;
}
export interface WebDetails {
  legal_name: string;
  searched: number;
  fields: Partial<Record<WebDetailField, WebSource>>;
  dropped: number;
  llm_live: boolean;
}

export interface VerifyResult {
  ok: boolean;
  count: number;
  head: string;
  checked_at: string;
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const data = await response.json();
      if (typeof data.detail === "string") detail = data.detail;
      else if (Array.isArray(data.detail))
        // FastAPI validation errors: "ein: String should match pattern ..."
        detail = data.detail
          .map((e: { loc?: unknown[]; msg?: string }) => `${String(e.loc?.at(-1) ?? "field").replace(/_/g, " ")}: ${e.msg}`)
          .join("; ");
      else detail = JSON.stringify(data.detail);
    } catch {
      // not JSON: keep the status text
    }
    throw new ApiError(detail, response.status);
  }
  return response.json() as Promise<T>;
}

const get = <T>(path: string) => call<T>("GET", path);
const post = <T>(path: string, body: unknown = {}) => call<T>("POST", path, body);
const put = <T>(path: string, body: unknown) => call<T>("PUT", path, body);

export const api = {
  settings: () => get<Settings>("/settings"),
  setProtection: (on: boolean) => put<{ protection: boolean }>("/protection", { on }),
  nonprofits: () => get<Nonprofit[]>("/nonprofits"),
  givers: () => get<Giver[]>("/givers"),

  causes: () => get<string[]>("/causes"),
  registry: (ein: string) => get<RegistryEntry>(`/registry/${encodeURIComponent(ein)}`),
  webDetails: (ein: string) => post<WebDetails>(`/registry/${encodeURIComponent(ein)}/web-details`),
  signUpNonprofit: (body: NonprofitSignUp) =>
    post<{ nonprofit: Nonprofit; check: Check }>("/nonprofits", body),
  signUpGiver: (body: GiverSignUp) => post<Giver>("/givers", body),

  giver: (id: string) => get<GiverView>(`/giver/${id}`),
  editMandate: (id: string, changes: Partial<Mandate>) =>
    put<Mandate>(`/giver/${id}/mandate`, changes),
  runAgent: (id: string) => post<RunSummary>(`/giver/${id}/run-agent`),
  approve: (id: string, askId: string) =>
    post<{ message: string }>(`/giver/${id}/approve/${askId}`),
  confirm: (id: string, nonprofitId: string) =>
    post<{ message: string }>(`/giver/${id}/confirm/${nonprofitId}`),
  demoAsk: (id: string, nonprofitId: string) =>
    post<DemoAskResult>(`/giver/${id}/demo-ask`, { nonprofit_id: nonprofitId }),

  profile: (id: string) => get<ProfileView>(`/nonprofit/${id}/profile`),
  agentView: (id: string) => get<Record<string, unknown>>(`/nonprofit/${id}/agent-view`),
  chat: (id: string, text: string) => post<ChatResult>(`/nonprofit/${id}/chat`, { text }),
  dropDocument: (id: string, filename: string, text: string) =>
    post<ChatResult>(`/nonprofit/${id}/documents`, { filename, text }),
  addProof: (id: string, filename: string, description: string, contentB64: string) =>
    post<ProfileView>(`/nonprofit/${id}/proofs`, {
      filename,
      description,
      content_b64: contentB64,
    }),
  outreach: (id: string) => get<OutreachView>(`/nonprofit/${id}/outreach`),
  funders: (id: string) => get<FundersView>(`/nonprofit/${id}/funders`),
  findFunders: (id: string) => post<FundersView>(`/nonprofit/${id}/funders`),
  events: (id: string) => get<EventsView>(`/nonprofit/${id}/events`),
  findEvents: (id: string, scope: EventScope, place: string | null) =>
    post<EventsView>(`/nonprofit/${id}/events`, { scope, place }),
  draft: (id: string, prospectId: string) =>
    post<{ text: string }>(`/nonprofit/${id}/prospects/${prospectId}/draft`),
  sendToGiver: (id: string, handle: string) =>
    post<{ sent: boolean; amount: number; text: string }>(`/nonprofit/${id}/givers/${handle}/ask`),

  attack: () => get<AttackView>("/attack"),
  runAttack: (isProtected: boolean, giverId: string) =>
    post<NaiveResult>("/attack", { protected: isProtected, giver_id: giverId }),

  ledger: () => get<LedgerView>("/ledger"),
  verifyChain: () => post<VerifyResult>("/ledger/verify"),
};
