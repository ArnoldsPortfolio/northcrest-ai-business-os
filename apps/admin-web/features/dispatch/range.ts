import type { CalendarView } from "./types";

export function formatCivil(year: number, month: number, day: number): string {
  return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

export function parseCivil(day: string): { year: number; month: number; day: number } {
  const [year, month, date] = day.split("-").map(Number);
  return { year, month, day: date };
}

export function addDays(day: string, count: number): string {
  const { year, month, day: date } = parseCivil(day);
  const shifted = new Date(Date.UTC(year, month - 1, date + count));
  return formatCivil(shifted.getUTCFullYear(), shifted.getUTCMonth() + 1, shifted.getUTCDate());
}

export function addMonths(day: string, count: number): string {
  const { year, month, day: date } = parseCivil(day);
  const first = new Date(Date.UTC(year, month - 1 + count, 1));
  const last = new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + 1, 0)).getUTCDate();
  return formatCivil(first.getUTCFullYear(), first.getUTCMonth() + 1, Math.min(date, last));
}

export function startOfWeek(day: string): string {
  return addDays(day, -weekdaySunday(day));
}

export function daysFor(anchor: string, view: CalendarView): string[] {
  if (view === "day") return [anchor];
  const start = view === "week" ? startOfWeek(anchor) : startOfWeek(monthFirst(anchor));
  const count = view === "week" ? 7 : 42;
  return Array.from({ length: count }, (_, index) => addDays(start, index));
}

export function shiftAnchor(anchor: string, view: CalendarView, direction: -1 | 1): string {
  if (view === "month") return addMonths(anchor, direction);
  const step = view === "week" ? 7 : 1;
  return addDays(anchor, direction * step);
}

export function rangeLabel(anchor: string, view: CalendarView): string {
  if (view === "day") return civilLabel(anchor, { weekday: "long", month: "short", day: "numeric", year: "numeric" });
  if (view === "month") return civilLabel(anchor, { month: "long", year: "numeric" });
  const days = daysFor(anchor, "week");
  const start = civilLabel(days[0], { month: "short", day: "numeric" });
  const end = civilLabel(days[6], { month: "short", day: "numeric", year: "numeric" });
  return `${start} – ${end}`;
}

export function civilLabel(day: string, options: Intl.DateTimeFormatOptions): string {
  const { year, month, day: date } = parseCivil(day);
  return new Intl.DateTimeFormat("en-US", { timeZone: "UTC", ...options }).format(new Date(Date.UTC(year, month - 1, date)));
}

export function sameMonth(day: string, anchor: string): boolean {
  return day.slice(0, 7) === anchor.slice(0, 7);
}

function monthFirst(day: string): string {
  const { year, month } = parseCivil(day);
  return formatCivil(year, month, 1);
}

function weekdaySunday(day: string): number {
  const { year, month, day: date } = parseCivil(day);
  return new Date(Date.UTC(year, month - 1, date)).getUTCDay();
}
