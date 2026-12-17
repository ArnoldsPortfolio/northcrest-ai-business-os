import { isoToLocalInput, zonedInputToIso } from "./clock";
import { HOUR_PX, HOUR_START } from "./place";

export const DRAG_TYPE = "application/x-calendar-entry";
export type DragRef = { kind: "job" | "meeting"; id: string };

export function encodeDrag(ref: DragRef): string {
  return JSON.stringify(ref);
}

export function decodeDrag(raw: string): DragRef | null {
  try {
    const value = JSON.parse(raw) as Partial<DragRef>;
    if ((value.kind === "job" || value.kind === "meeting") && typeof value.id === "string" && value.id)
      return { kind: value.kind, id: value.id };
  } catch {
    return null;
  }
  return null;
}

/** Vertical position inside a day column, as minutes after midnight, snapped to 15 minutes and kept inside the visible hours. */
export function minutesAtOffset(offsetPx: number, hourPx: number = HOUR_PX, firstHour: number = HOUR_START, hours = 12): number {
  const raw = firstHour * 60 + (offsetPx / hourPx) * 60;
  const snapped = Math.round(raw / 15) * 15;
  return Math.min(Math.max(snapped, firstHour * 60), (firstHour + hours) * 60 - 15);
}

function pad(value: number): string {
  return String(value).padStart(2, "0");
}

/** The same entry on another day, keeping its length. With no time given it keeps the time of day it had. */
export function movedTimes(
  startsAt: string,
  endsAt: string,
  targetDay: string,
  minutes: number | null,
  timeZone: string,
): { startsAt: string; endsAt: string } {
  const length = new Date(endsAt).getTime() - new Date(startsAt).getTime();
  const clock = minutes === null ? isoToLocalInput(startsAt, timeZone).slice(11) : `${pad(Math.floor(minutes / 60))}:${pad(minutes % 60)}`;
  const start = zonedInputToIso(`${targetDay}T${clock}`, timeZone);
  return { startsAt: start, endsAt: new Date(new Date(start).getTime() + length).toISOString() };
}
