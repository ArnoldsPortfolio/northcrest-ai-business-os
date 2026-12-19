export type Priority = "urgent" | "high" | "normal" | "low";
export type Status = "open" | "waiting" | "snoozed" | "resolved";

export type Message = {
  id: string;
  direction: "in" | "out";
  from_name: string;
  from_email: string;
  to_email: string;
  body: string;
  attachments: string[];
  delivered: boolean;
  sent_at: string;
  sent_by: string | null;
};

export type Thread = {
  id: string;
  subject: string;
  summary: string;
  contact_name: string;
  contact_email: string;
  category: string;
  priority: Priority;
  priority_reason: string;
  status: Status;
  needs_reply: boolean;
  owner_id: string | null;
  owner_name: string | null;
  follow_up_at: string | null;
  snoozed_until: string | null;
  last_message_at: string;
  account_id: string;
  account_label: string;
  account_address: string;
  overdue: boolean;
  next_action: string;
  priority_manual: boolean;
  contact_important: boolean;
  account_provider: string;
  follow_up_draft?: string;
  match?: string;
  messages?: Message[];
  notes?: Note[];
  tasks?: Task[];
  category_manual: boolean;
  reply_draft?: string;
  response_minutes?: number;
  events?: HistoryEvent[];
};

export type Account = {
  id: string;
  label: string;
  address: string;
  provider: string;
  last_synced_at: string | null;
  sync_error: string;
  failed: boolean;
  disconnected?: boolean;
};
export type Member = { id: string; full_name: string; role: string };
export type SummaryItem = { kind: "fact" | "suggestion"; text: string; thread_id: string | null };
export type SummarySection = { title: string; items: SummaryItem[] };
export type Summary = { since: string; sections: SummarySection[] };
export type Note = { id: string; body: string; created_at: string; author: string | null };
export type Task = {
  id: string;
  title: string;
  due_at: string | null;
  status: "suggested" | "open" | "done";
  source_text: string;
  owner_id: string | null;
  owner_name: string | null;
  completed_at: string | null;
};
export type Template = { id: string; name: string; body: string };
export type HistoryEvent = {
  id: string;
  kind: "assigned" | "status" | "priority" | "message";
  detail: string;
  created_at: string;
  actor: string | null;
};
export type Counts = {
  attention: number;
  needs_reply: number;
  waiting: number;
  overdue: number;
  unassigned: number;
  workload: number;
  snoozed: number;
};
export type Overview = {
  me: { id: string; full_name: string };
  counts: Counts;
  summary: Summary;
  accounts: Account[];
  members: Member[];
  categories: string[];
};

export type ListKey = "inbox" | "attention" | "needs_reply" | "waiting" | "overdue" | "workload" | "snoozed" | "resolved";

/** The five dashboard cards. Each one opens the list with the same name, and the count comes from the same filter. */
export const CARDS: { list: ListKey; title: string; hint: string }[] = [
  { list: "attention", title: "Needs attention", hint: "Urgent messages and pending decisions" },
  { list: "needs_reply", title: "Needs reply", hint: "Waiting on you" },
  { list: "waiting", title: "Waiting on others", hint: "You wrote last" },
  { list: "overdue", title: "Overdue follow-ups", hint: "Past the follow-up date" },
  { list: "workload", title: "Team workload", hint: "Unassigned or overdue" },
];

export const LIST_TITLES: Record<ListKey, string> = {
  inbox: "All open conversations",
  attention: "Needs attention",
  needs_reply: "Needs reply",
  waiting: "Waiting on others",
  overdue: "Overdue follow-ups",
  workload: "Team workload",
  snoozed: "Snoozed",
  resolved: "Resolved",
};

export type Filters = { list: ListKey; q: string; account: string; category: string; owner: string; sort: "priority" | "date" };

export const NO_FILTERS: Filters = { list: "inbox", q: "", account: "", category: "", owner: "", sort: "priority" };

const KEYS = ["list", "q", "account", "category", "owner", "sort"] as const;

/** Filters live in the address bar, so going to a conversation and back keeps them. */
export function filtersFromParams(get: (key: string) => string | null): Filters {
  const read = (key: (typeof KEYS)[number]) => get(key) ?? NO_FILTERS[key];
  const list = read("list") as ListKey;
  return {
    list: list in LIST_TITLES ? list : "inbox",
    q: read("q"),
    account: read("account"),
    category: read("category"),
    owner: read("owner"),
    sort: read("sort") === "date" ? "date" : "priority",
  };
}

export function toParams(filters: Filters, thread?: string | null): URLSearchParams {
  const params = new URLSearchParams();
  for (const key of KEYS) {
    if (filters[key] && filters[key] !== NO_FILTERS[key]) params.set(key, filters[key]);
  }
  if (thread) params.set("thread", thread);
  return params;
}

export function threadsPath(filters: Filters): string {
  const params = toParams({ ...filters, list: filters.list });
  params.set("list", filters.list);
  return `/v1/mail/threads?${params.toString()}`;
}

export const PRIORITY_LABEL: Record<Priority, string> = { urgent: "Urgent", high: "High", normal: "Normal", low: "Low" };
export const STATUS_LABEL: Record<Status, string> = { open: "Open", waiting: "Waiting", snoozed: "Snoozed", resolved: "Resolved" };

export function priorityTone(priority: Priority): "bad" | "warn" | "neutral" {
  return priority === "urgent" ? "bad" : priority === "high" ? "warn" : "neutral";
}

/** "3 hours ago" style age, so the list shows how long something has been waiting. */
export function age(iso: string, now: Date = new Date()): string {
  const minutes = Math.max(0, Math.round((now.getTime() - new Date(iso).getTime()) / 60000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} hr ago`;
  const days = Math.round(hours / 24);
  return `${days} day${days === 1 ? "" : "s"} ago`;
}

export type SnoozeChoice = { label: string; until: Date };

/** Later today, tomorrow morning, next Monday morning. */
export function snoozeChoices(now: Date = new Date()): SnoozeChoice[] {
  const later = new Date(now.getTime() + 4 * 3600_000);
  const tomorrow = new Date(now);
  tomorrow.setDate(now.getDate() + 1);
  tomorrow.setHours(9, 0, 0, 0);
  const monday = new Date(now);
  monday.setDate(now.getDate() + ((8 - now.getDay()) % 7 || 7));
  monday.setHours(9, 0, 0, 0);
  return [
    { label: "Later today", until: later },
    { label: "Tomorrow", until: tomorrow },
    { label: "Next week", until: monday },
  ];
}

export function accountsWithProblems(accounts: Account[]): Account[] {
  return accounts.filter((account) => account.failed);
}

/** "6 hr" without the "ago", for "Waiting 6 hr". */
export function waited(iso: string, now: Date = new Date()): string {
  return age(iso, now).replace(" ago", "");
}

export function followUpLabel(iso: string | null, overdue: boolean): string {
  if (!iso) return "";
  const day = new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });
  return overdue ? `Follow-up was due ${day}` : `Follow up ${day}`;
}

/** The value a date box needs ("2026-12-22") from a stored time, and back to a time a day's end. */
export function dayValue(iso: string | null): string {
  return iso ? new Date(iso).toISOString().slice(0, 10) : "";
}

export function endOfDay(day: string): string {
  return new Date(`${day}T17:00:00`).toISOString();
}

/** "since 9:30 AM" today, or "since Dec 18, 9:30 AM" if earlier. */
export function sinceLabel(iso: string, now: Date = new Date()): string {
  const when = new Date(iso);
  const time = when.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
  const sameDay = when.toDateString() === now.toDateString();
  return sameDay ? `since ${time}` : `since ${when.toLocaleDateString(undefined, { month: "short", day: "numeric" })}, ${time}`;
}

/** Fills {{first_name}}, {{name}}, {{subject}}, {{my_name}} and {{account}} in a quick reply. Unknown words are left as written. */
export function fillTemplate(body: string, thread: Thread, myName: string): string {
  const values: Record<string, string> = {
    first_name: (thread.contact_name || "there").split(" ")[0],
    name: thread.contact_name || thread.contact_email,
    subject: thread.subject,
    my_name: myName,
    account: thread.account_label,
  };
  return body.replace(/\{\{\s*(\w+)\s*\}\}/g, (whole, key: string) => values[key] ?? whole);
}

export function dueLabel(iso: string | null): string {
  return iso ? `Due ${new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" })}` : "No due date";
}

/** A value for a "datetime-local" box, in the person's own time. */
export function localInputValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export type Analytics = {
  range: { since: string; until: string; days: number };
  first_response: { answered: number; average_minutes: number | null; median_minutes: number | null; definition: string };
  unanswered: { count: number; definition: string };
  overdue: { count: number; definition: string };
  open_by_owner: { rows: { owner_id: string | null; owner_name: string; count: number }[]; total: number; definition: string };
  volume: { total: number; by_day: { day: string; count: number }[]; definition: string };
};

export type Drill = {
  metric: "first_response" | "unanswered" | "overdue" | "open" | "volume";
  label: string;
  owner?: string;
  day?: string;
};

/** "45 min", "2 hr 30 min", "1 day 3 hr". Nothing at all becomes a dash, never a misleading zero. */
export function formatMinutes(minutes: number | null): string {
  if (minutes === null) return "—";
  const whole = Math.round(minutes);
  if (whole < 60) return `${whole} min`;
  const hours = Math.floor(whole / 60);
  if (hours < 24) return whole % 60 ? `${hours} hr ${whole % 60} min` : `${hours} hr`;
  const days = Math.floor(hours / 24);
  return hours % 24 ? `${days} day${days === 1 ? "" : "s"} ${hours % 24} hr` : `${days} day${days === 1 ? "" : "s"}`;
}

export type Preset = "7" | "30" | "90" | "custom";

/** A date range that ends today and starts N-1 days earlier, as plain dates the API understands. */
export function presetRange(days: number, today: Date = new Date()): { since: string; until: string } {
  const day = (date: Date) =>
    `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
  const start = new Date(today);
  start.setDate(today.getDate() - (days - 1));
  return { since: day(start), until: day(today) };
}

export function drillPath(drill: Drill, since: string, until: string): string {
  const params = new URLSearchParams({ metric: drill.metric, since, until });
  if (drill.owner) params.set("owner", drill.owner);
  if (drill.day) params.set("day", drill.day);
  return `/v1/mail/analytics/conversations?${params.toString()}`;
}

/** The reason the server gave, when it sent one in its usual {"detail": "..."} form. */
export function serverDetail(error: Error): string {
  try {
    const parsed = JSON.parse(error.message) as { detail?: unknown };
    return typeof parsed.detail === "string" ? parsed.detail : "";
  } catch {
    return "";
  }
}

/** A starting guess for the mail server names from an address. The person can change them. */
export function guessServers(address: string): { imap: string; smtp: string } {
  const domain = address.split("@")[1]?.trim().toLowerCase() ?? "";
  if (!domain.includes(".")) return { imap: "", smtp: "" };
  return { imap: `imap.${domain}`, smtp: `smtp.${domain}` };
}
