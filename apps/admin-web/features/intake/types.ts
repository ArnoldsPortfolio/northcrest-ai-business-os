export type IntakeSource = {
  id: string;
  kind: "webhook" | "meta";
  label: string;
  key_hint: string;
  page_id: string | null;
  active: boolean;
  last_received_at: string | null;
  created_count: number;
  rejected_count: number;
};

export type IntakeEvent = {
  id: string;
  kind: string;
  outcome: "created" | "duplicate" | "rejected";
  reason: string;
  source_label: string | null;
  created_at: string;
};

export type IntakeOverview = { sources: IntakeSource[]; events: IntakeEvent[]; meta_ready: boolean };

export type Automation = { key: string; label: string; body: string; enabled: boolean; delay_minutes: number };

export type TextingStatus = {
  provider: string;
  live: boolean;
  note: string;
  settings: { from_number: string; quiet_start: string; quiet_end: string; business_name: string; help_reply: string; timezone: string };
  automations: Automation[];
  webhooks: { incoming: string; status: string };
  fields: string[];
};

export type ThreadRow = {
  key: string;
  contact_id: string | null;
  name: string;
  last: string;
  direction: string;
  status: string;
  at: string;
  unread: number;
};

export type ThreadMessage = {
  id: string;
  direction: "in" | "out";
  body: string;
  status: string;
  block_reason: string | null;
  error: string | null;
  automation_key: string | null;
  created_at: string;
};

export type Thread = {
  contact: { id: string; name: string; phone: string };
  consent: { state: "granted" | "stopped" | "none"; history: { granted: boolean; source: string; evidence: string; created_at: string }[] };
  messages: ThreadMessage[];
};

export const OUTCOME_WORDS: Record<IntakeEvent["outcome"], string> = {
  created: "Lead added",
  duplicate: "Already had it",
  rejected: "Not added",
};

export const CONSENT_WORDS: Record<Thread["consent"]["state"], string> = {
  granted: "Agreed to texts",
  stopped: "Asked us to stop",
  none: "No texting consent",
};

export function delayWords(minutes: number): string {
  if (minutes === 0) return "right away";
  if (minutes % 1440 === 0) return `${minutes / 1440} day${minutes === 1440 ? "" : "s"} later`;
  if (minutes % 60 === 0) return `${minutes / 60} hour${minutes === 60 ? "" : "s"} later`;
  return `${minutes} minutes later`;
}
