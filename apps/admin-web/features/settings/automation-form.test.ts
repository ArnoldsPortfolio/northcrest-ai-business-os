import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { DEFAULT_AUTOMATION, automationProblem, offsetsText, parseOffsets } from "./automation-form";

const form = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "AutomationScheduleForm.tsx");
const settings = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../app/(desk)/settings/page.tsx");

describe("automation schedule form", () => {
  it("starts with the 24h and 2h reminders and the 9 to 19 send window", () => {
    expect(DEFAULT_AUTOMATION.appointment_reminder_offsets_hours).toEqual([24, 2]);
    expect(DEFAULT_AUTOMATION.send_window_start_hour).toBe(9);
    expect(DEFAULT_AUTOMATION.send_window_end_hour).toBe(19);
    expect(offsetsText(DEFAULT_AUTOMATION.appointment_reminder_offsets_hours)).toBe("24, 2");
    expect(automationProblem(DEFAULT_AUTOMATION, "24, 2")).toBe("");
  });

  it("rejects a send window that does not start before it ends", () => {
    expect(automationProblem({ ...DEFAULT_AUTOMATION, send_window_start_hour: 19, send_window_end_hour: 9 }, "24, 2")).toMatch(
      /start before it ends/,
    );
    expect(parseOffsets("24, 2, 1, 4, 8")).toBeNull();
    expect(parseOffsets("24, 2")).toEqual([24, 2]);
  });

  it("is on the settings page and saves through the owner automation route", () => {
    const source = readFileSync(form, "utf8");
    const page = readFileSync(settings, "utf8");
    expect(page).toContain("AutomationScheduleForm");
    expect(source).toContain("Automation Schedule & Reminders");
    expect(source).toContain("/v1/automation/settings");
    expect(source).toContain("Save schedule");
  });
});
