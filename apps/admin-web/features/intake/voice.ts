export type VoiceSettings = {
  enabled: boolean;
  transfer_number: string;
  open_start: string;
  open_end: string;
  open_days: string;
  greeting: string;
  after_hours_message: string;
  emergency_words: string;
};

export type VoiceCall = {
  id: string;
  from_number: string;
  after_hours: boolean;
  outcome: string;
  urgent: boolean;
  lead_id: string | null;
  duration_seconds: number | null;
  answers: { step: number; text: string }[];
  created_at: string;
};

export type VoiceStatus = {
  provider_ready: boolean;
  number: string;
  settings: VoiceSettings;
  calls: VoiceCall[];
  endpoints: { voice: string; status: string };
};

export const DAYS: [string, string][] = [
  ["1", "Mon"],
  ["2", "Tue"],
  ["3", "Wed"],
  ["4", "Thu"],
  ["5", "Fri"],
  ["6", "Sat"],
  ["7", "Sun"],
];

const OUTCOMES: Record<string, string> = {
  started: "In progress",
  lead_saved: "Saved as a lead",
  transferred: "Connected to a person",
  no_details: "No details given",
  abandoned: "Hung up early",
};

export function outcomeLabel(outcome: string): string {
  return OUTCOMES[outcome] ?? outcome;
}

export function toggleDay(days: string, day: string): string {
  const set = new Set(days.split(",").filter(Boolean));
  if (set.has(day)) set.delete(day);
  else set.add(day);
  return [...set].sort().join(",");
}

export function daysLabel(days: string): string {
  const names = new Map(DAYS);
  const picked = days.split(",").filter(Boolean);
  return picked.length === 0 ? "none" : picked.map((day) => names.get(day) ?? day).join(", ");
}
