export type AssistantMode = "mock" | "live";

export type AssistantStatus = {
  mode: AssistantMode;
  model: string;
  voiceMode: string;
  openSuggestionCount: number;
  assistantName: string;
};

/** A photo, video or document sent in a chat. `url` opens it. */
export type ChatFile = {
  id: string;
  name: string;
  kind: "image" | "video" | "document";
  contentType: string;
  size: number;
  url: string;
};

export type AssistantMessage = {
  id: string;
  role: "owner" | "assistant" | "tool";
  modality: "text" | "voice";
  body: string;
  model: string | null;
  attachments?: ChatFile[];
};

export type Suggestion = {
  id: string;
  title: string;
  reason: string;
  actionKind: string;
  gateKind: "none" | "owner_confirm" | "human_interrupt";
  moneyImpactAmount: string | null;
  status: string;
  dedupeKey: string;
  prompt: string;
};

export type ThreadSummary = {
  id: string;
  title: string;
  channel: string;
  updatedAt: string | null;
  agentKey?: string;
};

export type DeskAgent = {
  key: string;
  name: string;
  kind: string;
  department: string | null;
  enabled: boolean;
  voice: string;
  tools: { name: string; available: boolean }[];
  subagents?: DeskAgent[];
};

export type AgentCatalogResponse = {
  personal: DeskAgent;
  departments: DeskAgent[];
};

export type AgentProfile = {
  agent: DeskAgent;
  status: "active" | "idle" | "disabled";
  health: { lastRunAt: string | null; errorRate: number | null; latencyMs: number | null; recentErrors: string[] };
  tasks: { current: { title: string }[]; recent: { id: string; body: string; createdAt: string | null }[] };
  permissions: string;
  voice: string;
};

export type ThreadDetail = {
  thread: ThreadSummary;
  messages: AssistantMessage[];
};

/** One thing the assistant proposes to do. It runs only after the owner confirms. */
export type ProposedAction = {
  id: string;
  kind: "add_contact" | "create_meeting" | "create_task" | "send_email";
  summary: string;
  details: Record<string, string>;
  status: "proposed" | "done" | "failed" | "cancelled" | "expired";
  note: string;
  href: string;
};

export type TurnResult = {
  reply: AssistantMessage;
  suggestions: Suggestion[];
  memoriesProposed: unknown[];
  mode: AssistantMode;
  outboundDraft?: { channel: "sms" | "email" | "voice"; body: string } | null;
  actions?: ProposedAction[];
  ownerMessageId?: string;
};
