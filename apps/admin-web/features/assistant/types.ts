export type AssistantMode = "mock" | "live";

export type AssistantStatus = {
  mode: AssistantMode;
  model: string;
  voiceMode: string;
  openSuggestionCount: number;
  assistantName: string;
};

export type AssistantMessage = {
  id: string;
  role: "owner" | "assistant" | "tool";
  modality: "text" | "voice";
  body: string;
  model: string | null;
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
};

export type ThreadSummary = {
  id: string;
  title: string;
  channel: string;
  updatedAt: string | null;
};

export type ThreadDetail = {
  thread: ThreadSummary;
  messages: AssistantMessage[];
};

export type TurnResult = {
  reply: AssistantMessage;
  suggestions: Suggestion[];
  memoriesProposed: unknown[];
  mode: AssistantMode;
};
