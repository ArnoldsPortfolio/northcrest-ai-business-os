import type { Sector } from "@/features/shared/sectors";
import type { FlowEdge, FlowGraph, FlowNode, FlowNodeKind } from "./types";

type Entry = {
  id: string;
  title: string;
  kind: FlowNodeKind;
  sector: Sector;
  iconKey: string;
  description: string;
  cell: [col: number, row: number];
  owner?: string;
};

/** Row 0 is the agent lane. Rows 1–5 follow the sector order, so the lanes read top to bottom. */
const ROW = { agents: 0, Marketing: 1, Sales: 2, Operations: 3, Finance: 4, "Customer Service": 5 } as const;

const FLOWS: Entry[] = [
  {
    id: "f1",
    title: "Lead capture",
    kind: "flow",
    sector: "Marketing",
    iconKey: "inbox",
    cell: [1, ROW.Marketing],
    owner: "agent-intake",
    description: "Every source becomes one tenant-scoped lead. Duplicates merge and re-score.",
  },
  {
    id: "f2",
    title: "Fast reply",
    kind: "flow",
    sector: "Marketing",
    iconKey: "zap",
    cell: [2, ROW.Marketing],
    owner: "agent-followup",
    description: "First reply is queued from the worker. No model call on the request path.",
  },
  {
    id: "f3",
    title: "Inbound call",
    kind: "flow",
    sector: "Customer Service",
    iconKey: "phone",
    cell: [2, ROW["Customer Service"]],
    owner: "agent-voice",
    description: "Greeting, disclosure when configured, one confirmed slot at a time.",
  },
  {
    id: "f4",
    title: "Qualify lead",
    kind: "flow",
    sector: "Sales",
    iconKey: "gauge",
    cell: [3, ROW.Sales],
    owner: "agent-qualification",
    description: "Scores 0–100 from named factors. Tier A, B, or C from the tenant thresholds.",
  },
  {
    id: "f5",
    title: "Booking",
    kind: "flow",
    sector: "Operations",
    iconKey: "calendar",
    cell: [4, ROW.Operations],
    owner: "agent-scheduling",
    description: "Three slots, one hold under the database constraint, no double book.",
  },
  {
    id: "f6",
    title: "Reminders",
    kind: "flow",
    sector: "Operations",
    iconKey: "bell",
    cell: [5, ROW.Operations],
    description: "T-24h and T-2h reminders, then at-risk and no-show handling.",
  },
  {
    id: "f7",
    title: "Quote build",
    kind: "flow",
    sector: "Sales",
    iconKey: "file",
    cell: [5, ROW.Sales],
    owner: "agent-quoting",
    description: "SKU and quantity only. The server prices. Margin floor and owner approval apply.",
  },
  {
    id: "f8",
    title: "Send quote",
    kind: "flow",
    sector: "Sales",
    iconKey: "send",
    cell: [6, ROW.Sales],
    description: "Link with a 14-day expiry, acceptance, and a deposit payment link.",
  },
  {
    id: "f9",
    title: "Job dispatch",
    kind: "flow",
    sector: "Operations",
    iconKey: "truck",
    cell: [6, ROW.Operations],
    description: "Match a technician by skill, area, and availability. Emergencies preempt.",
  },
  {
    id: "f10",
    title: "Invoicing",
    kind: "flow",
    sector: "Finance",
    iconKey: "receipt",
    cell: [6, ROW.Finance],
    owner: "agent-payments",
    description: "Checklist, sign-off, and an invoice that credits the deposit.",
  },
  {
    id: "f11",
    title: "Collections",
    kind: "flow",
    sector: "Finance",
    iconKey: "card",
    cell: [7, ROW.Finance],
    description: "Declined-card retries, reminders, and a final notice. The owner decides write-offs.",
  },
  {
    id: "f12",
    title: "Reviews",
    kind: "flow",
    sector: "Customer Service",
    iconKey: "star",
    cell: [7, ROW["Customer Service"]],
    owner: "agent-reviews",
    description: "Private rating first. A low rating is never sent to a public site.",
  },
  {
    id: "f13",
    title: "Win-back",
    kind: "flow",
    sector: "Customer Service",
    iconKey: "refresh",
    cell: [6, ROW["Customer Service"]],
    description: "Maintenance plans, recall scans, and win-back from lost quotes.",
  },
  {
    id: "f14",
    title: "Referrals",
    kind: "flow",
    sector: "Marketing",
    iconKey: "share",
    cell: [7, ROW.Marketing],
    description: "A happy customer refers a new lead. Rewards only for eligible referrers.",
  },
  {
    id: "f15",
    title: "Campaigns",
    kind: "flow",
    sector: "Marketing",
    iconKey: "megaphone",
    cell: [0, ROW.Marketing],
    description: "Phase 2. The owner approves the offer and budget cap. New leads enter at F1.",
  },
  {
    id: "f16",
    title: "Back office",
    kind: "flow",
    sector: "Finance",
    iconKey: "landmark",
    cell: [0, ROW.Finance],
    description: "Phase 2. Books, payroll preview, and filing reminders. A person submits and files.",
  },
  {
    id: "f17",
    title: "HR",
    kind: "flow",
    sector: "Operations",
    iconKey: "users",
    cell: [1, ROW.Operations],
    description: "Phase 2. Drafts the post and checklist. A person decides who to hire.",
  },
  {
    id: "f18",
    title: "Onboarding",
    kind: "flow",
    sector: "Operations",
    iconKey: "building",
    cell: [0, ROW.Operations],
    description: "Create the tenant, run the isolation test, connect mock adapters, then go live.",
  },
  {
    id: "f19",
    title: "Consent gate",
    kind: "flow",
    sector: "Customer Service",
    iconKey: "shield",
    cell: [3, ROW["Customer Service"]],
    description: "Every outbound message passes consent, quiet hours, and do-not-contact checks.",
  },
  {
    id: "f20",
    title: "Data rights",
    kind: "flow",
    sector: "Customer Service",
    iconKey: "eraser",
    cell: [4, ROW["Customer Service"]],
    description: "Verify identity, honor holds, delete or export within the clock.",
  },
  {
    id: "f21",
    title: "Owner digest",
    kind: "flow",
    sector: "Finance",
    iconKey: "chart",
    cell: [4, ROW.Finance],
    owner: "agent-summary",
    description: "Nightly and Monday ten-line digest of wins, risks, and next actions.",
  },
  {
    id: "f22",
    title: "Human help",
    kind: "flow",
    sector: "Operations",
    iconKey: "lifebuoy",
    cell: [7, ROW.Operations],
    owner: "agent-escalation",
    description: "Agents stop speaking. A person gets a context summary and an SLA clock.",
  },
  {
    id: "f23",
    title: "Error retry",
    kind: "flow",
    sector: "Operations",
    iconKey: "octagon",
    cell: [2, ROW.Operations],
    description: "Classify, back off 2s, 8s, 30s, then dead-letter with a safe fallback.",
  },
  {
    id: "db",
    title: "Postgres",
    kind: "data",
    sector: "Finance",
    iconKey: "database",
    cell: [2, ROW.Finance],
    description: "System of record. Row-level security. Numeric money.",
  },
];

/** Order across the agent lane, following the journey. */
const AGENTS: { id: string; title: string; short?: string; iconKey: string; sector: Sector; description: string }[] = [
  { id: "agent-intake", title: "Intake", iconKey: "bot", sector: "Marketing", description: "Captures the lead and confirms each slot." },
  {
    id: "agent-followup",
    title: "Follow-up",
    iconKey: "bot",
    sector: "Customer Service",
    description: "Templates, reminders, consent gate.",
  },
  {
    id: "agent-voice",
    title: "Voice receptionist",
    short: "Voice",
    iconKey: "mic",
    sector: "Customer Service",
    description: "Speaks. Delegates decisions. No database.",
  },
  {
    id: "agent-qualification",
    title: "Qualification",
    short: "Qualify",
    iconKey: "bot",
    sector: "Sales",
    description: "Scores 0–100 from named factors.",
  },
  {
    id: "agent-scheduling",
    title: "Scheduling",
    iconKey: "bot",
    sector: "Operations",
    description: "Holds a slot under the database constraint.",
  },
  { id: "agent-summary", title: "Manager summary", short: "Summary", iconKey: "bot", sector: "Finance", description: "Ten-line digest." },
  { id: "agent-quoting", title: "Quoting", iconKey: "bot", sector: "Sales", description: "Picks SKU and quantity. The server prices." },
  { id: "agent-payments", title: "Payments", iconKey: "bot", sector: "Finance", description: "Links and invoices. No card numbers." },
  { id: "agent-reviews", title: "Reviews", iconKey: "bot", sector: "Customer Service", description: "Private rating first." },
  { id: "agent-escalation", title: "Escalation", iconKey: "bot", sector: "Operations", description: "Stops the agents and opens a task." },
];

/** Handoffs written in ARCHITECTURE.md 8.4. Nothing here is an invented path. */
const HANDOFFS: [source: string, target: string, label: string][] = [
  ["f15", "f1", "new leads"],
  ["f14", "f1", "referral lead"],
  ["f1", "f2", "text lead"],
  ["f1", "f3", "live call"],
  ["f1", "db", "lead row"],
  ["f2", "f4", "reply"],
  ["f2", "f13", "cold lead"],
  ["f2", "f19", "consent gate"],
  ["f2", "f22", "emergency"],
  ["f3", "f4", "new request"],
  ["f3", "f5", "existing booking"],
  ["f3", "f9", "emergency"],
  ["f3", "f22", "human request"],
  ["f4", "f5", "tier A/B"],
  ["f4", "f13", "tier C"],
  ["f5", "f6", "booked"],
  ["f5", "f23", "calendar fails"],
  ["f5", "db", "appointment"],
  ["f6", "f9", "confirmed"],
  ["f6", "f13", "cancel"],
  ["f7", "f8", "approved"],
  ["f7", "f13", "rejected"],
  ["f8", "f9", "deposit"],
  ["f8", "f22", "payment fails"],
  ["f8", "db", "payment"],
  ["f9", "f10", "complete"],
  ["f10", "f11", "balance due"],
  ["f10", "f12", "paid in full"],
  ["f11", "f12", "paid"],
  ["f11", "f22", "dispute"],
  ["f12", "f14", "happy"],
  ["f12", "f22", "escalate"],
  ["f13", "f14", "no plan"],
  ["f16", "f22", "variance"],
  ["f16", "f23", "failure"],
  ["f17", "f9", "roster"],
  ["f18", "db", "tenant rows"],
  ["f19", "f20", "deletion ask"],
  ["f19", "db", "consent row"],
  ["db", "f21", "counts"],
  ["f21", "f22", "no ack"],
  ["f23", "f22", "booking, payment"],
];

const AGENT_COLUMNS = 7;
/** Agents alternate between two sub-rows so each one can be a full-width card. */
const AGENT_STAGGER = 0.48;

function flowNode(entry: Entry): FlowNode {
  const label = entry.kind === "data" ? "Data" : entry.id.toUpperCase();
  return {
    id: entry.id,
    title: entry.title,
    subtitle: `${label} · ${entry.sector}`,
    kind: entry.kind,
    sector: entry.sector,
    iconKey: entry.iconKey,
    description: entry.description,
    ownerAgentId: entry.owner ?? null,
    col: entry.cell[0],
    row: entry.cell[1],
  };
}

function agentNode(agent: (typeof AGENTS)[number], index: number): FlowNode {
  return {
    id: agent.id,
    title: agent.title,
    shortTitle: agent.short,
    subtitle: `Agent · ${agent.sector}`,
    kind: "agent",
    sector: agent.sector,
    iconKey: agent.iconKey,
    description: agent.description,
    ownerAgentId: null,
    col: (index * AGENT_COLUMNS) / (AGENTS.length - 1),
    row: index % 2 === 0 ? ROW.agents - AGENT_STAGGER : ROW.agents,
  };
}

function edge(source: string, target: string, label: string): FlowEdge {
  return { id: `${source}->${target}`, source, target, label };
}

export function buildCatalogGraph(): FlowGraph {
  const owns = FLOWS.filter((flow) => flow.owner).map((flow) => edge(flow.owner as string, flow.id, "owns"));
  return {
    nodes: [...AGENTS.map(agentNode), ...FLOWS.map(flowNode)],
    edges: [...HANDOFFS.map(([source, target, label]) => edge(source, target, label)), ...owns],
  };
}

export const FLOW_IDS = FLOWS.filter((flow) => flow.kind === "flow").map((flow) => flow.id);
export const LANE_ROWS = ROW;
