import type { AssistantPort } from "./ports";
import type { AssistantMessage, AssistantStatus, Suggestion, ThreadDetail, TurnResult } from "./types";

export function moneyLabel(amount: string | null): string | null {
  if (!amount) return null;
  const value = Number(amount);
  if (!Number.isFinite(value) || value === 0) return null;
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(value);
}

export function gateNote(suggestion: Suggestion): string | null {
  if (suggestion.gateKind !== "human_interrupt") return null;
  return "Needs your approval before anything changes.";
}

export function visibleMessages(messages: AssistantMessage[]): AssistantMessage[] {
  return messages.filter((message) => message.role !== "tool");
}

export function appendTurn(detail: ThreadDetail, text: string, turn: TurnResult, modality: "text" | "voice" = "text"): ThreadDetail {
  const owner: AssistantMessage = {
    id: `local-${detail.messages.length + 1}`,
    role: "owner",
    modality,
    body: text,
    model: null,
  };
  return { ...detail, messages: [...detail.messages, owner, turn.reply] };
}

export async function loadAssistant(
  port: AssistantPort,
  agentKey = "personal-assistant",
): Promise<{ detail: ThreadDetail; status: AssistantStatus; suggestions: Suggestion[] }> {
  const status = await port.status();
  const threads = await port.listThreads(agentKey);
  const summary = threads[0] ?? (await port.createThread("text", agentKey));
  const [detail, suggestions] = await Promise.all([port.getThread(summary.id), port.listSuggestions()]);
  return { detail, status, suggestions };
}
