import { formatCivil } from "./range";

export type ZonedParts = { year: number; month: number; day: number; hour: number; minute: number };

export function zonedParts(iso: string, timeZone: string): ZonedParts {
  const bag: Record<string, string> = {};
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(iso));
  for (const part of parts) bag[part.type] = part.value;
  let hour = Number(bag.hour);
  if (hour === 24) hour = 0;
  return { year: Number(bag.year), month: Number(bag.month), day: Number(bag.day), hour, minute: Number(bag.minute) };
}

export function dayKeyInZone(iso: string, timeZone: string): string {
  const parts = zonedParts(iso, timeZone);
  return formatCivil(parts.year, parts.month, parts.day);
}

export function minutesInZone(iso: string, timeZone: string): number {
  const parts = zonedParts(iso, timeZone);
  return parts.hour * 60 + parts.minute;
}

/** Wall-clock `YYYY-MM-DDTHH:mm` in `timeZone`, as a UTC instant. */
export function zonedInputToIso(localValue: string, timeZone: string): string {
  const [datePart, timePart] = localValue.split("T");
  const [year, month, day] = datePart.split("-").map(Number);
  const [hour, minute] = timePart.split(":").map(Number);
  const utcGuess = Date.UTC(year, month - 1, day, hour, minute);
  const settled = utcGuess - zoneOffsetMs(utcGuess - zoneOffsetMs(utcGuess, timeZone), timeZone);
  return new Date(settled).toISOString();
}

export function isoToLocalInput(iso: string, timeZone: string): string {
  const parts = zonedParts(iso, timeZone);
  const month = String(parts.month).padStart(2, "0");
  const day = String(parts.day).padStart(2, "0");
  const hour = String(parts.hour).padStart(2, "0");
  const minute = String(parts.minute).padStart(2, "0");
  return `${parts.year}-${month}-${day}T${hour}:${minute}`;
}

export function clockLabel(iso: string, timeZone: string): string {
  return new Intl.DateTimeFormat("en-US", { timeZone, hour: "numeric", minute: "2-digit" }).format(new Date(iso));
}

function zoneOffsetMs(utcMillis: number, timeZone: string): number {
  const parts = zonedParts(new Date(utcMillis).toISOString(), timeZone);
  return Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute) - utcMillis;
}
