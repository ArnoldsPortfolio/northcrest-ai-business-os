import type { AssistantPort } from "../ports";
import type {
  AgentCatalogResponse,
  AgentProfile,
  AssistantMessage,
  AssistantStatus,
  Suggestion,
  ThreadDetail,
  ThreadSummary,
  TurnResult,
} from "../types";

const QUOTE: Suggestion = {
  id: "sug-water-heater",
  title: "Review quote waiting for approval",
  reason: "Water heater replacement is waiting. The total on the quote is 6800.00.",
  actionKind: "open_quote_review",
  gateKind: "human_interrupt",
  moneyImpactAmount: "6800.00",
  status: "proposed",
  dedupeKey: "quote_needs_review:quote-water-heater",
};

const INVOICE: Suggestion = {
  id: "sug-invoice",
  title: "Follow up on an unpaid invoice",
  reason: "An invoice still has a balance of 420.00.",
  actionKind: "follow_up_invoice",
  gateKind: "human_interrupt",
  moneyImpactAmount: "420.00",
  status: "proposed",
  dedupeKey: "invoice_unpaid:invoice-420",
};

const SEEDED_MESSAGES: AssistantMessage[] = [
  {
    id: "msg-owner-1",
    role: "owner",
    modality: "text",
    body: "What should I look at today?",
    model: null,
  },
  {
    id: "msg-assistant-1",
    role: "assistant",
    modality: "text",
    body: "Open leads: 2. Quotes waiting for review: 1. Open jobs: 1. Open escalations: 1. The largest quote waiting is Water heater replacement at 6800.00.",
    model: "mock",
  },
];

const MOCK_DEPARTMENTS: AgentCatalogResponse["departments"] = [
  [
    "customer-service",
    "Customer Service",
    [
      ["cs-follow-up", "Follow-up"],
      ["cs-voice-receptionist", "Voice Receptionist"],
      ["cs-reviews", "Reviews"],
    ],
  ],
  [
    "marketing",
    "Marketing",
    [
      ["mkt-content", "Content"],
      ["mkt-ads", "Ads"],
      ["mkt-social", "Social Media"],
    ],
  ],
  [
    "sales",
    "Sales",
    [
      ["sales-lead-follow-up", "Lead Follow-up"],
      ["sales-quotes", "Quotes"],
      ["sales-pipeline", "Pipeline"],
    ],
  ],
  [
    "operations",
    "Operations",
    [
      ["ops-scheduling", "Scheduling"],
      ["ops-job-tracking", "Job Tracking"],
      ["ops-inventory", "Inventory"],
    ],
  ],
  [
    "finance",
    "Finance",
    [
      ["fin-invoicing", "Invoicing"],
      ["fin-collections", "Collections"],
      ["fin-expenses", "Expenses"],
    ],
  ],
].map(([key, name, children]) => ({
  key: String(key),
  name: String(name),
  kind: "department",
  department: String(key),
  enabled: false,
  voice: "Hailey",
  tools: [],
  subagents: (children as [string, string][]).map(([childKey, childName]) => ({
    key: childKey,
    name: childName,
    kind: "sub",
    department: String(key),
    enabled: false,
    voice: "Hailey",
    tools: [],
  })),
}));

/** Seeded Summit Peak desk. No network, no API key. */
export class MockAssistantAdapter implements AssistantPort {
  private messages = SEEDED_MESSAGES.map((message) => ({ ...message }));
  private suggestions = [QUOTE, INVOICE];
  private seq = 1;

  async status(): Promise<AssistantStatus> {
    return {
      mode: "mock",
      model: "gpt-6-luna",
      voiceMode: "push_to_talk",
      openSuggestionCount: this.suggestions.length,
      assistantName: "Personal Assistant Agent",
    };
  }

  async listThreads(agentKey = "personal-assistant"): Promise<ThreadSummary[]> {
    if (agentKey !== "personal-assistant") return [];
    return [
      { id: "thread-summit", title: "What should I look at today?", channel: "text", updatedAt: "2026-12-12T15:00:00.000Z", agentKey },
    ];
  }

  async createThread(channel: "text" | "voice" = "text", agentKey = "personal-assistant"): Promise<ThreadSummary> {
    return { id: "thread-summit", title: "", channel, updatedAt: "2026-12-12T15:00:00.000Z", agentKey };
  }

  async agents(): Promise<AgentCatalogResponse> {
    return {
      personal: {
        key: "personal-assistant",
        name: "Personal Assistant Agent",
        kind: "personal",
        department: null,
        enabled: true,
        voice: "Hailey",
        tools: [],
      },
      departments: MOCK_DEPARTMENTS,
    };
  }

  async saveDepartments(): Promise<AgentCatalogResponse> {
    return this.agents();
  }

  async profile(): Promise<AgentProfile> {
    const catalog = await this.agents();
    return {
      agent: catalog.personal,
      status: "idle",
      health: { lastRunAt: null, errorRate: null, latencyMs: null, recentErrors: [] },
      tasks: { current: [], recent: [] },
      permissions: "Read only. Owner and dispatcher.",
      voice: "Hailey",
    };
  }

  async getThread(): Promise<ThreadDetail> {
    const threads = await this.listThreads();
    return { thread: threads[0], messages: this.messages.map((message) => ({ ...message })) };
  }

  async listSuggestions(): Promise<Suggestion[]> {
    return this.suggestions.map((item) => ({ ...item }));
  }

  async sendMessage(_threadId: string, text: string): Promise<TurnResult> {
    this.seq += 1;
    const reply: AssistantMessage = {
      id: `msg-assistant-${this.seq}`,
      role: "assistant",
      modality: "text",
      body: "Open leads: 2. Quotes waiting for review: 1. The largest quote waiting is Water heater replacement at 6800.00.",
      model: "mock",
    };
    this.messages = [...this.messages, { id: `msg-owner-${this.seq}`, role: "owner", modality: "text", body: text, model: null }, reply];
    return { reply, suggestions: await this.listSuggestions(), memoriesProposed: [], mode: "mock" };
  }
}
