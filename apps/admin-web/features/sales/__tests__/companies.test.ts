import { describe, expect, it } from "vitest";
import { BLANK_ROWS, COMPANY_COLUMNS, blankRows } from "../companies";

describe("companies crm", () => {
  it("has CRM column titles and blank rows", () => {
    expect(COMPANY_COLUMNS[0]).toBe("Company");
    expect(COMPANY_COLUMNS).toContain("Primary contact");
    expect(COMPANY_COLUMNS).toContain("Deal value");
    expect(blankRows()).toHaveLength(BLANK_ROWS);
    expect(blankRows(3)).toEqual([0, 1, 2]);
  });
});
