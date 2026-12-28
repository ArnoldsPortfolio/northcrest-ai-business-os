import type { AssistantPort, StreamOptions } from "../ports";
import type {
  AgentCatalogResponse,
  AgentProfile,
  AssistantMessage,
  AssistantStatus,
  ChatFile,
  ProposedAction,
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
  prompt: "Review quote waiting for approval",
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
  prompt: "Follow up on an unpaid invoice",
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

type StoredThread = ThreadSummary & { messages: AssistantMessage[] };

function seedThreads(): StoredThread[] {
  return [
    {
      id: "thread-summit",
      title: "What should I look at today?",
      channel: "text",
      updatedAt: "2026-12-12T15:00:00.000Z",
      agentKey: "personal-assistant",
      messages: SEEDED_MESSAGES.map((message) => ({ ...message })),
    },
    {
      id: "thread-invoice",
      title: "Unpaid invoice follow-up",
      channel: "text",
      updatedAt: "2026-12-11T18:30:00.000Z",
      agentKey: "personal-assistant",
      messages: [
        { id: "msg-inv-owner", role: "owner", modality: "text", body: "Which invoice is still open?", model: null },
        { id: "msg-inv-assistant", role: "assistant", modality: "text", body: "An invoice still has a balance of 420.00.", model: "mock" },
      ],
    },
    {
      id: "thread-quotes",
      title: "Open quotes",
      channel: "text",
      updatedAt: "2026-12-10T14:00:00.000Z",
      agentKey: "sales-quotes",
      messages: [
        { id: "msg-quote-owner", role: "owner", modality: "text", body: "What quotes are waiting?", model: null },
        {
          id: "msg-quote-assistant",
          role: "assistant",
          modality: "text",
          body: "Mock reply for sales-quotes. No model is called. The API runs this turn on the assistant graph.",
          model: "mock",
        },
      ],
    },
  ];
}

function summaryOf(thread: StoredThread): ThreadSummary {
  return { id: thread.id, title: thread.title, channel: thread.channel, updatedAt: thread.updatedAt, agentKey: thread.agentKey };
}

/**
 * Seeded Summit Peak desk. No network and no model call.
 * Department chats here are a stub. The API adapter runs the assistant graph.
 */
export class MockAssistantAdapter implements AssistantPort {
  private threads = seedThreads();
  private departments = MOCK_DEPARTMENTS.map((department) => ({
    ...department,
    subagents: department.subagents?.map((child) => ({ ...child })),
  }));
  private suggestions = [QUOTE, INVOICE];
  private seq = 1;
  private lastOwnerId = "";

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
    return this.threads
      .filter((thread) => thread.agentKey === agentKey)
      .slice()
      .sort((left, right) => (right.updatedAt ?? "").localeCompare(left.updatedAt ?? ""))
      .map(summaryOf);
  }

  async createThread(channel: "text" | "voice" = "text", agentKey = "personal-assistant"): Promise<ThreadSummary> {
    this.seq += 1;
    const created: StoredThread = {
      id: `thread-${this.seq}`,
      title: "",
      channel,
      updatedAt: new Date().toISOString(),
      agentKey,
      messages: [],
    };
    this.threads = [created, ...this.threads];
    return summaryOf(created);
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
      departments: this.departments.map((department) => ({
        ...department,
        subagents: department.subagents?.map((child) => ({ ...child, enabled: department.enabled })),
      })),
    };
  }

  async saveDepartments(enabled: string[]): Promise<AgentCatalogResponse> {
    const chosen = new Set(enabled);
    this.departments = this.departments.map((department) => ({ ...department, enabled: chosen.has(department.key) }));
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

  async getThread(threadId: string): Promise<ThreadDetail> {
    const found = this.requireThread(threadId);
    return { thread: summaryOf(found), messages: found.messages.map((message) => ({ ...message })) };
  }

  async renameThread(threadId: string, title: string): Promise<ThreadSummary> {
    const found = this.requireThread(threadId);
    found.title = title.trim().slice(0, 80);
    found.updatedAt = new Date().toISOString();
    return summaryOf(found);
  }

  async deleteThread(threadId: string): Promise<void> {
    this.threads = this.threads.filter((thread) => thread.id !== threadId);
  }

  async listSuggestions(): Promise<Suggestion[]> {
    return this.suggestions.map((item) => ({ ...item }));
  }

  private actionRows = new Map<string, ProposedAction>();

  /** Demo only: reads the message for contact, meeting, task and email asks. The live API asks the model. */
  private proposeActions(text: string): ProposedAction[] {
    const found: Omit<ProposedAction, "id" | "status" | "note" | "href">[] = [];
    if (/contact/i.test(text)) {
      found.push({
        kind: "add_contact",
        summary: "Add contact Valerie Michaels",
        details: { Name: "Valerie Michaels", Email: "val@example.com" },
      });
    }
    if (/meeting|schedule/i.test(text)) {
      found.push({
        kind: "create_meeting",
        summary: "Schedule $1 million business deal with Val",
        details: { When: "Tomorrow, 1:00 PM", Minutes: "60" },
      });
    }
    if (/task|remind/i.test(text)) {
      found.push({ kind: "create_task", summary: "Create task: Make proposal for Val", details: { Due: "Today" } });
    }
    if (/email/i.test(text)) {
      found.push({
        kind: "send_email",
        summary: "Email: Your week ahead",
        details: { To: "You", Subject: "Your week ahead", Body: "Meetings for the next 7 days, plus a quote to end on." },
      });
    }
    return found.map((item) => {
      this.seq += 1;
      const row: ProposedAction = { ...item, id: `action-${this.seq}`, status: "proposed", note: "", href: "" };
      this.actionRows.set(row.id, row);
      return { ...row };
    });
  }

  async confirmAction(actionId: string): Promise<ProposedAction> {
    const row = this.actionRows.get(actionId);
    if (!row) throw new Error("That action was not found.");
    if (row.status === "proposed") {
      row.status = row.kind === "send_email" ? "failed" : "done";
      row.note = row.kind === "send_email" ? "Email isn't set up on this server. Nothing was sent." : "Saved.";
      row.href = row.kind === "create_meeting" ? "/dispatch" : "";
    }
    return { ...row };
  }

  async cancelAction(actionId: string): Promise<ProposedAction> {
    const row = this.actionRows.get(actionId);
    if (!row) throw new Error("That action was not found.");
    if (row.status === "proposed") {
      row.status = "cancelled";
      row.note = "Cancelled. Nothing was changed.";
    }
    return { ...row };
  }

  /** Demo only: a short pause, then the reply in word chunks, so the thinking and streaming states can be seen. */
  async streamMessage(
    threadId: string,
    text: string,
    onDelta: (delta: string) => void,
    _modality?: "text" | "voice",
    signal?: AbortSignal,
    options: StreamOptions = {},
  ): Promise<TurnResult> {
    const thread = this.threads.find((item) => item.id === threadId);
    if (thread && options.editMessageId) {
      const at = thread.messages.findIndex((item) => item.id === options.editMessageId);
      if (at >= 0) thread.messages = thread.messages.slice(0, at);
    }
    const turn = await this.sendMessage(threadId, text, "text", options.attachmentIds);
    const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
    const stopIfAsked = () => {
      if (signal?.aborted) throw new DOMException("Stopped", "AbortError");
    };
    await pause(500);
    stopIfAsked();
    // Demo only: the real app reports the lookups the agent actually ran.
    if (/open|lead|quote|invoice|busy|sales/i.test(text)) {
      options.onActivity?.({ id: "demo-1", label: "Counting open work", state: "active" });
      await pause(600);
      stopIfAsked();
      options.onActivity?.({ id: "demo-1", label: "Counting open work", state: "done" });
    }
    for (const word of turn.reply.body.split(/(?<=\s)/)) {
      onDelta(word);
      await pause(35);
      stopIfAsked();
    }
    return { ...turn, ownerMessageId: this.lastOwnerId };
  }

  private files = new Map<string, ChatFile>();

  /** Demo only: the file stays in this browser tab. */
  async uploadAttachment(file: File): Promise<ChatFile> {
    this.seq += 1;
    const kind = file.type.startsWith("image/") ? "image" : file.type.startsWith("video/") ? "video" : "document";
    const saved: ChatFile = {
      id: `file-${this.seq}`,
      name: file.name,
      kind,
      contentType: file.type,
      size: file.size,
      url: URL.createObjectURL(file),
    };
    this.files.set(saved.id, saved);
    return saved;
  }

  async sendMessage(threadId: string, text: string, _modality?: "text" | "voice", attachmentIds: string[] = []): Promise<TurnResult> {
    this.seq += 1;
    const thread = this.threads.find((item) => item.id === threadId);
    const personal = !thread || thread.agentKey === "personal-assistant";
    const reply: AssistantMessage = {
      id: `msg-assistant-${this.seq}`,
      role: "assistant",
      modality: "text",
      body: personal
        ? "Open leads: 2. Quotes waiting for review: 1. The largest quote waiting is Water heater replacement at 6800.00."
        : `Mock reply for ${thread.agentKey}. No model is called. The API runs this turn on the assistant graph.`,
      model: "mock",
    };
    const attachments = attachmentIds.map((id) => this.files.get(id)).filter((item): item is ChatFile => Boolean(item));
    const owner: AssistantMessage = {
      id: `msg-owner-${this.seq}`,
      role: "owner",
      modality: "text",
      body: text,
      model: null,
      ...(attachments.length > 0 ? { attachments } : {}),
    };
    this.lastOwnerId = owner.id;
    if (thread) {
      thread.messages = [...thread.messages, owner, reply];
      if (!thread.title.trim()) thread.title = text.trim().slice(0, 80);
      thread.updatedAt = new Date().toISOString();
    }
    const all = await this.listSuggestions();
    const aboutMoney = /invoice|unpaid|balance|paid|owe/i.test(text);
    const suggestions = aboutMoney
      ? [...all].sort((a, b) => Number(b.actionKind === "follow_up_invoice") - Number(a.actionKind === "follow_up_invoice"))
      : all;
    return { reply, suggestions, memoriesProposed: [], mode: "mock", actions: this.proposeActions(text) };
  }

  private requireThread(threadId: string): StoredThread {
    const found = this.threads.find((thread) => thread.id === threadId);
    if (!found) throw new Error("Chat not found");
    return found;
  }
}
