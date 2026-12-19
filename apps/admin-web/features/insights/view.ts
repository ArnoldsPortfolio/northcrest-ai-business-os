const CATEGORY: Record<string, string> = {
  urgent: "Urgent",
  complaint: "Unhappy customer",
  billing: "Billing",
  quote: "Quote request",
  scheduling: "Scheduling",
  general: "General",
};

export function categoryLabel(category: string): string {
  return CATEGORY[category] ?? "General";
}

export function money(value: number): string {
  return value.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
}

export function agingRows(aging: Record<string, number>): { label: string; amount: number }[] {
  const order: [string, string][] = [
    ["current", "Not due yet"],
    ["1-30", "1 to 30 days late"],
    ["31-60", "31 to 60 days late"],
    ["60+", "Over 60 days late"],
  ];
  return order.map(([key, label]) => ({ label, amount: aging[key] ?? 0 }));
}

export function renewalLabel(daysLeft: number): string {
  if (daysLeft <= 0) return "Renews today";
  return daysLeft === 1 ? "Renews tomorrow" : `Renews in ${daysLeft} days`;
}

export type ModelUsage = {
  days: number;
  turns: number;
  model_calls: number;
  prompt_tokens: number;
  completion_tokens: number;
  per_turn: { model_calls: number | null; prompt_tokens: number | null; completion_tokens: number | null };
  by_kind: Array<{ kind: string; calls: number; prompt_tokens: number; completion_tokens: number }>;
};

export function tokenText(value: number | null): string {
  if (value === null) return "no data yet";
  return new Intl.NumberFormat("en-US").format(value);
}

/** One plain line about what a chat turn costs, from measured numbers only. */
export function usageLine(usage: ModelUsage): string {
  if (usage.turns === 0) return `No chat turns in the last ${usage.days} days.`;
  const { per_turn: each } = usage;
  return `${usage.turns} chat turns. Each used about ${tokenText(each.prompt_tokens)} tokens in and ${tokenText(each.completion_tokens)} out, across ${each.model_calls} model calls.`;
}
