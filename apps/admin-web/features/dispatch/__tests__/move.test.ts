import { describe, expect, it } from "vitest";
import { decodeDrag, encodeDrag, minutesAtOffset, movedTimes } from "../move";

const ZONE = "America/Los_Angeles";

describe("moving calendar entries", () => {
  it("keeps the length and the time of day when dropped on another day", () => {
    const moved = movedTimes("2026-12-17T17:00:00.000Z", "2026-12-17T18:30:00.000Z", "2026-12-19", null, ZONE);
    expect(moved).toEqual({ startsAt: "2026-12-19T17:00:00.000Z", endsAt: "2026-12-19T18:30:00.000Z" });
  });

  it("uses the dropped time when one is given", () => {
    const moved = movedTimes("2026-12-17T17:00:00.000Z", "2026-12-17T18:00:00.000Z", "2026-12-18", 14 * 60 + 30, ZONE);
    expect(moved.startsAt).toBe("2026-12-18T22:30:00.000Z");
    expect(moved.endsAt).toBe("2026-12-18T23:30:00.000Z");
  });

  it("snaps a drop position to 15 minutes inside the visible hours", () => {
    expect(minutesAtOffset(0)).toBe(7 * 60);
    expect(minutesAtOffset(48)).toBe(8 * 60);
    expect(minutesAtOffset(60)).toBe(8 * 60 + 15);
    expect(minutesAtOffset(-100)).toBe(7 * 60);
    expect(minutesAtOffset(9999)).toBe(19 * 60 - 15);
  });

  it("reads back only a well-formed drag", () => {
    expect(decodeDrag(encodeDrag({ kind: "job", id: "a1" }))).toEqual({ kind: "job", id: "a1" });
    expect(decodeDrag("not json")).toBeNull();
    expect(decodeDrag('{"kind":"goal","id":"x"}')).toBeNull();
    expect(decodeDrag('{"kind":"job"}')).toBeNull();
  });
});

describe("starting an entry from a click", () => {
  it("ends one hour after the clicked time and stays inside the day", async () => {
    const { plusHour } = await import("../components/editor-sheet");
    expect(plusHour("09:15")).toBe("10:15");
    expect(plusHour("23:00")).toBe("23:00");
  });
});
