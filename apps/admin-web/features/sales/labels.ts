/** Words the owner sees. The stored stage words stay on the server. */

export const STAGE_LABELS = {
  new: "New",
  contacted: "Talked to",
  quoted: "Quote sent",
  won: "Won",
  lost: "Lost",
} as const;

export const STAGES = ["new", "contacted", "quoted", "won", "lost"] as const;

export type Stage = (typeof STAGES)[number];

const SOURCE_LABELS: Record<string, string> = {
  web: "Web",
  web_form: "Web form",
  call: "Phone",
  simulator: "Practice",
};

export function stageLabel(stage: string): string {
  if (stage in STAGE_LABELS) return STAGE_LABELS[stage as Stage];
  return "New";
}

export function sourceLabel(source: string): string {
  const key = source.trim().toLowerCase();
  return SOURCE_LABELS[key] ?? "Other";
}

export function percent(rate: number | null): string {
  if (rate === null) return "—";
  return `${Math.round(rate * 100)}%`;
}

export function money(amount: string | null): string {
  if (!amount) return "—";
  return `$${amount}`;
}

export function hours(value: number | null): string {
  if (value === null) return "—";
  if (value < 1) return `${Math.round(value * 60)} min`;
  return `${value} h`;
}
