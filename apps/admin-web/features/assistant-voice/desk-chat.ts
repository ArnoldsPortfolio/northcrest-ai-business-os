import type { Suggestion } from "@/features/assistant/types";

export const QUICK_CHIPS = ["What needs me?", "What's on the schedule?", "Any unpaid invoices?"] as const;

export function nextReveal(shown: string, full: string, step = 24): string {
  if (shown.length >= full.length) return full;
  return full.slice(0, Math.min(full.length, shown.length + step));
}

export function decideCard(cards: Suggestion[], id: string, status: "applied" | "dismissed"): Suggestion[] {
  return cards.map((card) =>
    card.id === id && !card.prompt.endsWith("· applied") && !card.prompt.endsWith("· dismissed")
      ? { ...card, prompt: `${card.title} · ${status}` }
      : card,
  );
}
