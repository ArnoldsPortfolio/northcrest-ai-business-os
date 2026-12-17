import { describe, expect, it } from "vitest";
import { SOURCES, describeSummary, errorText, mappingToSend, pasteToFile, totalReady } from "./wizard";

const summary = { rows: 10, ready: 8, needs_fix: 2, new_people: 6, existing_people: 2, repeat_rows: 0 };

describe("import wizard helpers", () => {
  it("describes a check in plain words", () => {
    expect(describeSummary(summary, "leads")).toBe("8 of 10 ready · 6 new people · 2 already in the app · 2 skipped, need a fix");
    expect(describeSummary(summary, "appointments")).toBe("8 of 10 ready · 2 skipped, need a fix");
    expect(describeSummary({ ...summary, rows: 0, ready: 0 }, "leads")).toBe("This sheet has no rows.");
  });
  it("never sends an empty mapping", () => {
    expect(mappingToSend({ Name: "full_name", Junk: "" })).toEqual({ Name: "full_name" });
    expect(mappingToSend({ Junk: "" })).toEqual({ _: "" });
  });
  it("adds up what is ready across sheets", () => {
    expect(totalReady([{ batch_id: "a", summary, problems: [], mapping: {} }, undefined])).toBe(8);
  });
  it("turns pasted text into a csv file", async () => {
    const file = pasteToFile("  Name\tPhone\nAna\t303  ");
    expect(file.name).toBe("pasted.csv");
    expect(await file.text()).toBe("Name\tPhone\nAna\t303");
  });
  it("reads the server's message", () => {
    expect(errorText(new Error('{"detail":"Use a .csv or .xlsx file."}'))).toBe("Use a .csv or .xlsx file.");
    expect(errorText(new Error("boom"))).toBe("boom");
  });
  it("offers every common source", () => {
    expect(SOURCES.map((item) => item.name)).toEqual(expect.arrayContaining(["Excel", "Google Sheets", "HubSpot", "Something else"]));
  });
});
