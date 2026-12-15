/** Home shortcuts. Each one either asks the assistant or opens the matching desk page. */

export type QuickId = "call-list" | "follow-up" | "jobs" | "invoice";

export type QuickTarget = { send: string } | { href: string };

export const QUICK_ACTIONS: { id: QuickId; label: string }[] = [
  { id: "call-list", label: "Call list" },
  { id: "follow-up", label: "Follow up quotes" },
  { id: "jobs", label: "Today's jobs" },
  { id: "invoice", label: "Send invoice" },
];

export const HOME_CHIPS = ["Who needs a callback?", "Draft a quote", "Summarize my day"] as const;

/** The tiles and chips stay only while the thread is still empty and nothing is in flight. */
export function showAssistantThread(messageCount: number, pending: boolean, sending: boolean): boolean {
  return messageCount > 0 || pending || sending;
}

export function quickTarget(id: QuickId, canSeeMoney: boolean): QuickTarget {
  if (id === "call-list") return { send: "Who is on the call list?" };
  if (id === "follow-up") return { send: "Which quotes should I follow up?" };
  if (id === "jobs") return { href: "/dispatch" };
  if (canSeeMoney) return { href: "/invoices" };
  return { send: "Which invoices are unpaid?" };
}
