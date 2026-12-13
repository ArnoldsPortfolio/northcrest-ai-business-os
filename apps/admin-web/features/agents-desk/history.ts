import type { ThreadSummary } from "@/features/assistant/types";

const TITLE_LIMIT = 80;

export function historyTitle(title: string): string {
  const cleaned = title.trim();
  if (!cleaned) return "New chat";
  return cleaned;
}

export function formatChatTime(iso: string | null): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

/** Null means the field is empty. The server still rejects a title over 80 characters. */
export function cleanedTitle(value: string): string | null {
  const cleaned = value.trim();
  if (!cleaned) return null;
  return cleaned.slice(0, TITLE_LIMIT);
}

export function conversationsForAgent(threads: ThreadSummary[], agentKey: string): ThreadSummary[] {
  return threads
    .filter((thread) => (thread.agentKey ?? "personal-assistant") === agentKey)
    .slice()
    .sort((left, right) => (right.updatedAt ?? "").localeCompare(left.updatedAt ?? ""));
}
