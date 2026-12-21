export type AutomationSettings = {
  timezone: string;
  morning_briefing_hour: number;
  evening_briefing_hour: number;
  briefings_enabled: boolean;
  appointment_reminders_enabled: boolean;
  appointment_reminder_offsets_hours: number[];
  send_window_start_hour: number;
  send_window_end_hour: number;
};

export const DEFAULT_AUTOMATION: AutomationSettings = {
  timezone: "America/Los_Angeles",
  morning_briefing_hour: 6,
  evening_briefing_hour: 17,
  briefings_enabled: true,
  appointment_reminders_enabled: true,
  appointment_reminder_offsets_hours: [24, 2],
  send_window_start_hour: 9,
  send_window_end_hour: 19,
};

export function offsetsText(hours: number[]): string {
  return hours.join(", ");
}

export function parseOffsets(text: string): number[] | null {
  const parts = text
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean);
  if (parts.length < 1 || parts.length > 4) return null;
  const hours = parts.map((part) => Number(part));
  if (hours.some((hour) => !Number.isInteger(hour) || hour < 1 || hour > 168)) return null;
  return [...new Set(hours)].sort((a, b) => b - a);
}

export function automationProblem(form: AutomationSettings, offsets: string): string {
  if (!form.timezone.trim()) return "Add a time zone, like America/Los_Angeles.";
  if (!hourOk(form.morning_briefing_hour) || !hourOk(form.evening_briefing_hour)) {
    return "Briefing hours must be whole hours from 0 to 23.";
  }
  if (form.morning_briefing_hour >= form.evening_briefing_hour) {
    return "The morning briefing must be earlier than the evening briefing.";
  }
  if (!hourOk(form.send_window_start_hour) || !hourOk(form.send_window_end_hour)) {
    return "The send window must use whole hours from 0 to 23.";
  }
  if (form.send_window_start_hour >= form.send_window_end_hour) {
    return "The send window must start before it ends, for example 9 to 19.";
  }
  if (!parseOffsets(offsets)) return "Enter 1 to 4 reminder times in hours, like 24, 2.";
  return "";
}

function hourOk(value: number): boolean {
  return Number.isInteger(value) && value >= 0 && value <= 23;
}
