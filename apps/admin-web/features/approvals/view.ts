export type PendingAction = {
  id: string;
  kind: string;
  summary: string;
  details: Record<string, string>;
  status: string;
  fields?: Record<string, unknown>;
  expires_at?: string;
  can_answer?: boolean;
};

export type ApprovalRule = { kind: string; max_amount: string | number | null };

const KIND_NAMES: Record<string, string> = {
  add_contact: "Adding contacts",
  create_task: "Creating tasks",
  create_meeting: "Scheduling meetings",
  send_email: "Sending email",
  create_quote: "Drafting quotes",
};

/** Plain name for a standing rule, with its dollar cap when it has one. */
export function ruleLabel(rule: ApprovalRule): string {
  const name = KIND_NAMES[rule.kind] ?? rule.kind.replace(/_/g, " ");
  if (rule.max_amount === null || rule.max_amount === undefined) return name;
  const cap = Number(rule.max_amount);
  return Number.isFinite(cap) ? `${name} up to $${cap.toLocaleString("en-US", { maximumFractionDigits: 0 })}` : name;
}

/** Whole days left before a waiting item expires, never negative. */
export function daysLeft(expiresAt: string | undefined, now: Date = new Date()): number | null {
  if (!expiresAt) return null;
  const end = new Date(expiresAt).getTime();
  if (Number.isNaN(end)) return null;
  return Math.max(Math.ceil((end - now.getTime()) / 86_400_000), 0);
}

/** The fields an owner can change before approving: text and numbers only, sent back as text. */
export function editableFields(fields: Record<string, unknown> | undefined): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [key, value] of Object.entries(fields ?? {})) {
    if (typeof value === "string" || typeof value === "number") out[key] = String(value);
  }
  return out;
}

/** Only what changed, so an untouched card is approved exactly as it was shown. */
export function changedFields(before: Record<string, string>, after: Record<string, string>): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [key, value] of Object.entries(after)) if (before[key] !== value) out[key] = value;
  return out;
}

export type LedgerRow = {
  id: string;
  agent_key: string;
  tool: string;
  level: number;
  approval: string;
  summary: string;
  state: string;
  error: string;
  created_at: string;
};

export type ApprovalsPayload = { pending: PendingAction[]; recent: LedgerRow[]; rules?: ApprovalRule[] };

/** Plain-words state names, so the timeline never shows a raw database value. */
const STATES: Record<string, string> = {
  created: "Created",
  queued: "Queued",
  running: "Running",
  awaiting_approval: "Waiting for you",
  approved: "Approved",
  rejected: "Blocked",
  completed: "Done",
  failed: "Failed",
  partial: "Partly done",
  canceled: "Cancelled",
  expired: "Expired",
};

const LEVELS: Record<number, string> = {
  1: "Read only",
  2: "Organizes in the app",
  3: "Needs your say-so",
  4: "Your decision only",
};

const AGENTS: Record<string, string> = {
  personal_assistant: "Personal Assistant",
  receptionist: "Receptionist",
  sales: "Sales",
};

export function stateLabel(state: string): string {
  return STATES[state] ?? "Unknown";
}

export function levelLabel(level: number): string {
  return LEVELS[level] ?? "Unknown";
}

export function agentLabel(key: string): string {
  return AGENTS[key] ?? (key ? key.replace(/_/g, " ") : "Assistant");
}

/** Failed and blocked rows stand out; finished rows stay calm. */
export function stateTone(state: string): "good" | "bad" | "wait" | "quiet" {
  if (state === "completed" || state === "approved") return "good";
  if (state === "failed" || state === "rejected" || state === "expired") return "bad";
  if (state === "awaiting_approval" || state === "queued" || state === "running") return "wait";
  return "quiet";
}

export function approvalLabel(approval: string): string {
  if (approval === "owner_request") return "You asked for it";
  if (approval === "card") return "You confirmed it";
  if (approval === "blocked") return "Not allowed";
  return "No approval needed";
}
