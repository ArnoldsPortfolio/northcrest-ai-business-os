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

export function appendTurn(
  detail: ThreadDetail,
  text: string,
  turn: TurnResult,
  modality: "text" | "voice" = "text",
  sent?: AssistantMessage,
): ThreadDetail {
  const prior = detail.messages[detail.messages.length - 2];
  const last = detail.messages[detail.messages.length - 1];
  if (prior?.role === "owner" && prior.body === text && last?.role === "assistant" && last.body === turn.reply.body) {
    return detail;
  }
  const base: AssistantMessage = sent ?? {
    id: `local-${detail.messages.length + 1}`,
    role: "owner",
    modality,
    body: text,
    model: null,
  };
  // The server's id lets this line be edited later.
  const owner = turn.ownerMessageId ? { ...base, id: turn.ownerMessageId } : base;
  return { ...detail, messages: [...detail.messages, owner, turn.reply] };
}

/** One send is one owner line and one reply. An identical pair in a row is the same send. */
export function oneReply(messages: AssistantMessage[]): AssistantMessage[] {
  const kept: AssistantMessage[] = [];
  for (let index = 0; index < messages.length; index += 1) {
    const current = messages[index];
    const next = messages[index + 1];
    const previousOwner = kept[kept.length - 2];
    const previousReply = kept[kept.length - 1];
    const repeated =
      current.role === "owner" &&
      next?.role === "assistant" &&
      previousOwner?.role === "owner" &&
      previousReply?.role === "assistant" &&
      previousOwner.body === current.body &&
      previousReply.body === next.body;
    if (repeated) {
      index += 1;
      continue;
    }
    kept.push(current);
  }
  return kept;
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
