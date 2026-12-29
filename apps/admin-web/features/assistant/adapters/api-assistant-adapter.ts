import { api, apiForm } from "@/lib/api";
import type { AssistantPort, StreamOptions } from "../ports";
import { takeEvents } from "../sse";
import type {
  AgentCatalogResponse,
  AgentProfile,
  AssistantMessage,
  AssistantStatus,
  ChatFile,
  DeskAgent,
  ProposedAction,
  Suggestion,
  ThreadDetail,
  ThreadSummary,
  TurnResult,
} from "../types";

export type RequestFn = <T>(path: string, init?: RequestInit) => Promise<T>;

type StatusDto = {
  mode: "mock" | "live";
  model: string;
  voice_mode: string;
  open_suggestion_count: number;
  assistant_name: string;
};

type ThreadDto = { id: string; title: string; channel: string; updated_at: string | null; agent_key?: string };

type AgentDto = {
  key: string;
  name: string;
  kind: string;
  department: string | null;
  enabled: boolean;
  voice: string;
  tools: { name: string; available: boolean }[];
  subagents?: AgentDto[];
};

type CatalogDto = { personal: AgentDto; departments: AgentDto[] };

type ProfileDto = {
  agent: AgentDto;
  status: AgentProfile["status"];
  health: { last_run_at: string | null; error_rate: number | null; latency_ms: number | null; recent_errors: string[] };
  tasks: { current: { title: string }[]; recent: { id: string; body: string; created_at: string | null }[] };
  permissions: string;
  voice: string;
};

type FileDto = { id: string; name: string; kind: ChatFile["kind"]; content_type: string; size: number; message_id: string };

type MessageDto = { id: string; role: AssistantMessage["role"]; modality: "text" | "voice"; body: string; model: string | null };

type SuggestionDto = {
  id: string;
  title: string;
  reason: string;
  action_kind: Suggestion["actionKind"];
  gate_kind: Suggestion["gateKind"];
  money_impact_amount: string | null;
  status: string;
  dedupe_key: string;
  prompt?: string;
};

export class ApiAssistantAdapter implements AssistantPort {
  constructor(private readonly request: RequestFn = api) {}

  async status(): Promise<AssistantStatus> {
    const body = await this.request<StatusDto>("v1/assistant/status");
    return mapStatus(body);
  }

  async listThreads(agentKey = "personal-assistant"): Promise<ThreadSummary[]> {
    const body = await this.request<{ items: ThreadDto[] }>(`v1/assistant/threads?agent_key=${encodeURIComponent(agentKey)}`);
    return body.items.map(mapThread);
  }

  async createThread(channel: "text" | "voice", agentKey = "personal-assistant"): Promise<ThreadSummary> {
    const body = await this.request<ThreadDto>("v1/assistant/threads", {
      method: "POST",
      body: JSON.stringify({ channel, agent_key: agentKey }),
    });
    return mapThread(body);
  }

  async agents(): Promise<AgentCatalogResponse> {
    return mapCatalog(await this.request<CatalogDto>("v1/assistant/agents"));
  }

  async saveDepartments(enabled: string[]): Promise<AgentCatalogResponse> {
    return mapCatalog(
      await this.request<CatalogDto>("v1/assistant/departments", {
        method: "PUT",
        body: JSON.stringify({ enabled }),
      }),
    );
  }

  async profile(agentKey: string): Promise<AgentProfile> {
    const body = await this.request<ProfileDto>(`v1/assistant/agents/${encodeURIComponent(agentKey)}/profile`);
    return mapProfile(body);
  }

  async getThread(threadId: string): Promise<ThreadDetail> {
    const body = await this.request<{ thread: ThreadDto; messages: MessageDto[] }>(`v1/assistant/threads/${threadId}`);
    const files = await this.request<{ items: FileDto[] }>(`v1/assistant/threads/${threadId}/attachments`).catch(() => ({
      items: [] as FileDto[],
    }));
    const byMessage = new Map<string, ChatFile[]>();
    for (const item of Array.isArray(files?.items) ? files.items : [])
      byMessage.set(item.message_id, [...(byMessage.get(item.message_id) ?? []), mapFile(item)]);
    return {
      thread: mapThread(body.thread),
      messages: body.messages.map((message) => ({ ...mapMessage(message), attachments: byMessage.get(message.id) })),
    };
  }

  async uploadAttachment(file: File): Promise<ChatFile> {
    const form = new FormData();
    form.append("file", file);
    return mapFile(await apiForm<FileDto>("v1/assistant/attachments", form, "POST"));
  }

  async renameThread(threadId: string, title: string): Promise<ThreadSummary> {
    const body = await this.request<ThreadDto>(`v1/assistant/threads/${threadId}`, {
      method: "PATCH",
      body: JSON.stringify({ title }),
    });
    return mapThread(body);
  }

  async deleteThread(threadId: string): Promise<void> {
    await this.request<{ deleted: boolean }>(`v1/assistant/threads/${threadId}`, { method: "DELETE" });
  }

  async listSuggestions(): Promise<Suggestion[]> {
    const body = await this.request<{ items: SuggestionDto[] }>("v1/assistant/suggestions");
    return body.items.map(mapSuggestion);
  }

  async sendMessage(threadId: string, text: string, modality: "text" | "voice" = "text"): Promise<TurnResult> {
    const body = await this.request<{
      reply: MessageDto;
      suggestions: SuggestionDto[];
      memories_proposed: unknown[];
      mode: "mock" | "live";
      actions?: ProposedAction[];
    }>(`v1/assistant/threads/${threadId}/messages`, {
      method: "POST",
      body: JSON.stringify({ text, modality }),
    });
    return {
      reply: mapMessage(body.reply),
      suggestions: body.suggestions.map(mapSuggestion),
      memoriesProposed: body.memories_proposed,
      actions: body.actions ?? [],
      mode: body.mode,
    };
  }

  async confirmAction(actionId: string): Promise<ProposedAction> {
    return this.request<ProposedAction>(`v1/assistant/actions/${actionId}/confirm`, { method: "POST" });
  }

  async cancelAction(actionId: string): Promise<ProposedAction> {
    return this.request<ProposedAction>(`v1/assistant/actions/${actionId}/cancel`, { method: "POST" });
  }

  async streamMessage(
    threadId: string,
    text: string,
    onDelta: (delta: string) => void,
    modality: "text" | "voice" = "text",
    signal?: AbortSignal,
    options: StreamOptions = {},
  ): Promise<TurnResult> {
    const response = await fetch(`/api/backend/v1/assistant/threads/${threadId}/stream`, {
      signal,
      method: "POST",
      headers: { "content-type": "application/json", accept: "text/event-stream" },
      body: JSON.stringify({ text, modality, edit_message_id: options.editMessageId, attachment_ids: options.attachmentIds ?? [] }),
    });
    if (!response.ok || !response.body) {
      throw new Error(await streamFailure(response));
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let pending = "";
    let reply: AssistantMessage | null = null;
    let suggestions: Suggestion[] = [];
    let outboundDraft: TurnResult["outboundDraft"] = null;
    let actions: ProposedAction[] = [];
    let ownerMessageId: string | undefined;
    while (true) {
      const step = await reader.read();
      if (step.done) break;
      pending += decoder.decode(step.value, { stream: true });
      const parsed = takeEvents(pending);
      pending = parsed.rest;
      for (const event of parsed.events) {
        if (event.error) throw new Error(event.error);
        if (event.delta) onDelta(event.delta);
        if (event.activity) options.onActivity?.(event.activity);
        if (event.owner_message_id) ownerMessageId = event.owner_message_id;
        if (event.reply) reply = mapMessage(event.reply);
        if (event.suggestions) suggestions = (event.suggestions as SuggestionDto[]).map(mapSuggestion);
        if (event.outbound_draft?.body) outboundDraft = mapOutbound(event.outbound_draft);
        if (event.actions) actions = event.actions as ProposedAction[];
      }
    }
    if (!reply) throw new Error("The message was not sent.");
    return { reply, suggestions, memoriesProposed: [], mode: "live", outboundDraft, actions, ownerMessageId };
  }
}

export function mapStatus(body: StatusDto): AssistantStatus {
  return {
    mode: body.mode,
    model: body.model,
    voiceMode: body.voice_mode,
    openSuggestionCount: body.open_suggestion_count,
    assistantName: body.assistant_name,
  };
}

async function streamFailure(response: Response): Promise<string> {
  const raw = await response.text();
  try {
    const parsed = JSON.parse(raw) as { detail?: unknown };
    if (typeof parsed.detail === "string" && parsed.detail) return parsed.detail;
  } catch {
    // not JSON
  }
  return "The message was not sent.";
}

export function mapThread(body: ThreadDto): ThreadSummary {
  return { id: body.id, title: body.title, channel: body.channel, updatedAt: body.updated_at, agentKey: body.agent_key };
}

export function mapMessage(body: MessageDto): AssistantMessage {
  return { id: body.id, role: body.role, modality: body.modality, body: body.body, model: body.model };
}

export function mapOutbound(body: { channel?: string; body?: string }): TurnResult["outboundDraft"] {
  const channel = body.channel === "email" || body.channel === "voice" ? body.channel : "sms";
  const text = (body.body || "").trim();
  if (!text) return null;
  return { channel, body: text };
}

export function mapAgent(body: AgentDto): DeskAgent {
  return {
    key: body.key,
    name: body.name,
    kind: body.kind,
    department: body.department,
    enabled: body.enabled,
    voice: body.voice,
    tools: body.tools,
    subagents: body.subagents?.map(mapAgent),
  };
}

export function mapCatalog(body: CatalogDto): AgentCatalogResponse {
  return { personal: mapAgent(body.personal), departments: body.departments.map(mapAgent) };
}

export function mapProfile(body: ProfileDto): AgentProfile {
  return {
    agent: mapAgent(body.agent),
    status: body.status,
    health: {
      lastRunAt: body.health.last_run_at,
      errorRate: body.health.error_rate,
      latencyMs: body.health.latency_ms,
      recentErrors: body.health.recent_errors,
    },
    tasks: {
      current: body.tasks.current,
      recent: body.tasks.recent.map((row) => ({ id: row.id, body: row.body, createdAt: row.created_at })),
    },
    permissions: body.permissions,
    voice: body.voice,
  };
}

export function mapSuggestion(body: SuggestionDto): Suggestion {
  return {
    id: body.id,
    title: body.title,
    reason: body.reason,
    actionKind: body.action_kind,
    gateKind: body.gate_kind,
    moneyImpactAmount: body.money_impact_amount,
    status: body.status,
    dedupeKey: body.dedupe_key,
    prompt: body.prompt ?? "",
  };
}

function mapFile(item: Pick<FileDto, "id" | "name" | "kind" | "content_type" | "size">): ChatFile {
  return {
    id: item.id,
    name: item.name,
    kind: item.kind,
    contentType: item.content_type,
    size: item.size,
    url: `/api/backend/v1/assistant/attachments/${item.id}`,
  };
}
