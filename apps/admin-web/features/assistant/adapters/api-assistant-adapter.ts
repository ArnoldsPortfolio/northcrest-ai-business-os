import { api } from "@/lib/api";
import type { AssistantPort } from "../ports";
import type { AssistantMessage, AssistantStatus, Suggestion, ThreadDetail, ThreadSummary, TurnResult } from "../types";

export type RequestFn = <T>(path: string, init?: RequestInit) => Promise<T>;

type StatusDto = {
  mode: "mock" | "live";
  model: string;
  voice_mode: string;
  open_suggestion_count: number;
  assistant_name: string;
};

type ThreadDto = { id: string; title: string; channel: string; updated_at: string | null };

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
};

export class ApiAssistantAdapter implements AssistantPort {
  constructor(private readonly request: RequestFn = api) {}

  async status(): Promise<AssistantStatus> {
    const body = await this.request<StatusDto>("v1/assistant/status");
    return mapStatus(body);
  }

  async listThreads(): Promise<ThreadSummary[]> {
    const body = await this.request<{ items: ThreadDto[] }>("v1/assistant/threads");
    return body.items.map(mapThread);
  }

  async createThread(channel: "text" | "voice"): Promise<ThreadSummary> {
    const body = await this.request<ThreadDto>("v1/assistant/threads", {
      method: "POST",
      body: JSON.stringify({ channel }),
    });
    return mapThread(body);
  }

  async getThread(threadId: string): Promise<ThreadDetail> {
    const body = await this.request<{ thread: ThreadDto; messages: MessageDto[] }>(`v1/assistant/threads/${threadId}`);
    return { thread: mapThread(body.thread), messages: body.messages.map(mapMessage) };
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
    }>(`v1/assistant/threads/${threadId}/messages`, {
      method: "POST",
      body: JSON.stringify({ text, modality }),
    });
    return {
      reply: mapMessage(body.reply),
      suggestions: body.suggestions.map(mapSuggestion),
      memoriesProposed: body.memories_proposed,
      mode: body.mode,
    };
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

export function mapThread(body: ThreadDto): ThreadSummary {
  return { id: body.id, title: body.title, channel: body.channel, updatedAt: body.updated_at };
}

export function mapMessage(body: MessageDto): AssistantMessage {
  return { id: body.id, role: body.role, modality: body.modality, body: body.body, model: body.model };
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
  };
}
