import { describe, expect, it } from "vitest";
import { canManageDispatch } from "../access";
import { MockDispatchAdapter } from "../adapters/mock-dispatch-adapter";
import { dayKeyInZone, zonedInputToIso } from "../clock";
import { coversDay, dayInQuarter, isQuarterMarker, placeTimed, quarterOverlaps, sliceLabel, sliceOnDay } from "../place";
import { daysFor, shiftAnchor, startOfWeek } from "../range";
import { moveRow, parseTabs, rowsFromSettings, settingsFromRows } from "../tabs";

describe("dispatch calendar", () => {
  it("keeps the company's tab order and falls back when the default is hidden", () => {
    expect(parseTabs(["goals", "jobs", "goals"], "goals").tabs).toEqual(["goals", "jobs"]);
    expect(parseTabs(["meetings"], "jobs").defaultTab).toBe("meetings");
    expect(parseTabs([], "jobs").tabs).toEqual(["jobs", "meetings", "goals", "personal", "all"]);
  });

  it("turns a checked list into a layout and refuses an empty one", () => {
    const rows = rowsFromSettings({ tabs: ["goals", "meetings"], defaultTab: "goals" });
    expect(rows.map((row) => `${row.id}:${row.on}`)).toEqual(["goals:true", "meetings:true", "jobs:false", "personal:false", "all:false"]);
    expect(settingsFromRows(moveRow(rows, 0, 1), "goals")?.tabs).toEqual(["meetings", "goals"]);
    expect(
      settingsFromRows(
        rows.map((row) => ({ ...row, on: false })),
        "jobs",
      ),
    ).toBeNull();
  });

  it("starts weeks on Sunday and shifts a month without leaving the month", () => {
    expect(startOfWeek("2026-12-16")).toBe("2026-12-13");
    expect(daysFor("2026-12-13", "month")[0]).toBe("2026-11-29");
    expect(daysFor("2026-12-13", "month")).toHaveLength(42);
    expect(shiftAnchor("2026-01-31", "month", 1)).toBe("2026-02-28");
  });

  it("places a Los Angeles morning visit on that calendar day", () => {
    const iso = zonedInputToIso("2026-12-13T09:00", "America/Los_Angeles");
    expect(iso).toBe("2026-12-13T17:00:00.000Z");
    expect(dayKeyInZone(iso, "America/Los_Angeles")).toBe("2026-12-13");
    const placed = placeTimed(9 * 60, 11 * 60);
    expect(placed.kind).toBe("block");
    expect(placeTimed(5 * 60, 6 * 60)).toEqual({ kind: "outside", side: "before" });
    expect(coversDay("2026-12-13T06:30:00.000Z", "2026-12-13T08:30:00.000Z", "2026-12-13", "America/Los_Angeles")).toBe(true);
    expect(sliceOnDay("2026-12-13T06:30:00.000Z", "2026-12-13T08:30:00.000Z", "2026-12-13", "America/Los_Angeles").start).toBe(0);
    expect(sliceLabel("2026-12-13T06:30:00.000Z", "2026-12-13T08:30:00.000Z", "2026-12-13", "America/Los_Angeles")).toBe(
      "12:00 AM – 12:30 AM",
    );
  });

  it("shows a quarterly goal on the quarter, including the first of each month", () => {
    expect(dayInQuarter("2026-12-13", 2026, 4)).toBe(true);
    expect(dayInQuarter("2026-12-13", 2026, 1)).toBe(false);
    expect(isQuarterMarker("2026-12-01", 2026, 4)).toBe(true);
    expect(isQuarterMarker("2026-12-13", 2026, 4)).toBe(false);
    expect(quarterOverlaps(2026, 4, "2026-12-13", "2026-12-20")).toBe(true);
    expect(quarterOverlaps(2026, 2, "2026-08-01", "2026-09-01")).toBe(false);
  });

  it("lets owners and dispatchers manage, and technicians read", () => {
    expect(canManageDispatch("owner")).toBe(true);
    expect(canManageDispatch("admin")).toBe(true);
    expect(canManageDispatch("dispatcher")).toBe(true);
    expect(canManageDispatch("technician")).toBe(false);
    expect(canManageDispatch("platform_admin")).toBe(false);
  });

  it("keeps a saved meeting on the mock board", async () => {
    const port = new MockDispatchAdapter(() => new Date("2026-12-13T18:00:00.000Z"));
    await port.createMeeting({
      title: "Parts review",
      notes: "",
      location: "Bay 2",
      startsAt: "2026-12-14T16:00:00.000Z",
      endsAt: "2026-12-14T16:30:00.000Z",
    });
    const board = await port.loadBoard({ anchor: "2026-12-14", view: "day" });
    expect(board.meetings.map((meeting) => meeting.title)).toContain("Parts review");
    expect(board.jobs.map((job) => job.technicianName)).toContain("Riley Brooks");
    expect(board.tabs.tabs).toEqual(["jobs", "meetings", "goals", "personal", "all"]);
  });
});
