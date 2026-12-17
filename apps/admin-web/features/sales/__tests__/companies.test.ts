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

describe("companyRow", () => {
  it("turns a saved company into a row and dashes what is missing", async () => {
    const { companyRow } = await import("../companies");
    const row = companyRow({
      id: "1",
      name: "Fox Dental",
      industry: "",
      city: "Reno",
      stage: "New",
      deal_value: "9000.00",
      last_contacted_at: null,
      contact_name: "Riley",
      email: null,
      phone: null,
    });
    expect(row.Company).toBe("Fox Dental");
    expect(row["Deal value"]).toBe("$9,000");
    expect(row.Industry).toBe("—");
    expect(row["Primary contact"]).toBe("Riley");
  });
});
