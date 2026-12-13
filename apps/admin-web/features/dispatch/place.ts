import { dayKeyInZone, minutesInZone } from "./clock";
import { formatCivil } from "./range";

export const HOUR_START = 7;
export const HOUR_END = 19;
export const HOUR_PX = 48;

export const HOURS = Array.from({ length: HOUR_END - HOUR_START }, (_, index) => HOUR_START + index);

export type TimedPlacement = { kind: "outside"; side: "before" | "after" } | { kind: "block"; top: number; height: number };

export function quarterSpan(year: number, quarter: number): { start: string; end: string } {
  const startMonth = (quarter - 1) * 3 + 1;
  const start = formatCivil(year, startMonth, 1);
  const end = quarter === 4 ? formatCivil(year + 1, 1, 1) : formatCivil(year, startMonth + 3, 1);
  return { start, end };
}

export function dayInQuarter(day: string, year: number, quarter: number): boolean {
  const span = quarterSpan(year, quarter);
  return day >= span.start && day < span.end;
}

export function isQuarterMarker(day: string, year: number, quarter: number): boolean {
  if (!day.endsWith("-01")) return false;
  return dayInQuarter(day, year, quarter);
}

export function quarterOverlaps(year: number, quarter: number, firstDay: string, lastExclusive: string): boolean {
  const span = quarterSpan(year, quarter);
  return span.start < lastExclusive && span.end > firstDay;
}

/** True when the visit overlaps this calendar day in the tenant zone, including one that started yesterday. */
export function coversDay(startIso: string, endIso: string, day: string, timeZone: string): boolean {
  const start = dayKeyInZone(startIso, timeZone);
  const end = dayKeyInZone(new Date(Date.parse(endIso) - 1).toISOString(), timeZone);
  return day >= start && day <= end;
}

/** Minutes of the visit that fall on this day. A spill from yesterday starts at midnight. */
export function sliceOnDay(startIso: string, endIso: string, day: string, timeZone: string): { start: number; end: number } {
  const startDay = dayKeyInZone(startIso, timeZone);
  const endDay = dayKeyInZone(new Date(Date.parse(endIso) - 1).toISOString(), timeZone);
  const start = startDay === day ? minutesInZone(startIso, timeZone) : 0;
  const rawEnd = endDay === day ? minutesInZone(endIso, timeZone) : 24 * 60;
  return { start, end: Math.max(rawEnd, start + 15) };
}

export function minuteLabel(minutes: number): string {
  const capped = minutes >= 24 * 60 ? 0 : minutes;
  const hour = Math.floor(capped / 60);
  const minute = capped % 60;
  const suffix = hour < 12 ? "AM" : "PM";
  const face = hour % 12 || 12;
  return `${face}:${String(minute).padStart(2, "0")} ${suffix}`;
}

export function sliceLabel(startIso: string, endIso: string, day: string, timeZone: string): string {
  const slice = sliceOnDay(startIso, endIso, day, timeZone);
  return `${minuteLabel(slice.start)} – ${minuteLabel(slice.end)}`;
}

export function placeTimed(startMin: number, endMin: number): TimedPlacement {
  const dayStart = HOUR_START * 60;
  const dayEnd = HOUR_END * 60;
  if (endMin <= dayStart) return { kind: "outside", side: "before" };
  if (startMin >= dayEnd) return { kind: "outside", side: "after" };
  const topMin = Math.max(startMin, dayStart);
  const botMin = Math.min(endMin, dayEnd);
  const span = Math.max(botMin - topMin, 20);
  return { kind: "block", top: ((topMin - dayStart) / 60) * HOUR_PX, height: (span / 60) * HOUR_PX };
}

export function statusWord(status: string): string {
  const words: Record<string, string> = {
    held: "Held",
    booked: "Booked",
    in_progress: "In progress",
    done: "Done",
    cancelled: "Cancelled",
    no_show: "No show",
    planned: "Planned",
    on_track: "On track",
    at_risk: "At risk",
    scheduled: "Scheduled",
    quoted: "Quoted",
    standard: "Standard",
  };
  return words[status] ?? status;
}

export function quarterLabel(year: number, quarter: number): string {
  return `Q${quarter} ${year}`;
}
