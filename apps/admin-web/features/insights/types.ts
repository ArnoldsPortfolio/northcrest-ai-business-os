export type Recommendation = { key: string; weight: number; title: string; why: string; href: string };
export type InboxRow = {
  id: string;
  contact_name: string;
  channel: string;
  category: string;
  priority: number;
  summary: string;
  draft_reply: string;
  received_at: string;
};
export type OverdueRow = { id: string; contact_name: string; balance: number; days_late: number; follow_up: string };
export type QuietLead = { id: string; contact_name: string; problem: string; idle_days: number; tier: string | null };
export type LowReview = { id: string; contact_name: string; rating: number; status: string };
export type Renewal = { id: string; name: string; contract_end: string; days_left: number; monthly_cost: number };

export type Overview = {
  briefing: { kind: "morning" | "evening"; text: string };
  recommendations: Recommendation[];
  meetings: string[];
  tasks: string[];
  owed: number;
  paid_30d: number;
  open_leads: number;
  unread: number;
};

export type Details = {
  inbox: InboxRow[];
  finance: { owed: number; paid_30d: number; aging: Record<string, number>; overdue: OverdueRow[] };
  sales: { open: number; quiet: QuietLead[]; new_top_tier: number };
  reputation: { count: number; average: number | null; needs_reply: LowReview[] };
  vendors: { renewing: Renewal[]; monthly_cost: number };
  recommendations: Recommendation[];
};

export type Vendor = {
  id: string;
  name: string;
  category: string;
  contact_email: string;
  monthly_cost: number;
  contract_end: string | null;
  status: string;
  notes: string;
};
