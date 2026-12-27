import { describe, expect, it } from "vitest";
import { filterLeads, stageCounts } from "../filter";

const leads = [
  { stage: "new", name: "Avery Collins", phone: "7025551001", email: "" },
  { stage: "contacted", name: "Sam Okafor", phone: "7025551004", email: "sam@example.test" },
  { stage: "won", name: "Lee Navarro", phone: "7025551007", email: "" },
  { stage: "mystery", name: "Odd Stage", phone: "", email: "" },
];

describe("sales filters", () => {
  it("counts every stage, treating an unknown stage as New", () => {
    expect(stageCounts(leads)).toEqual({ all: 4, new: 2, contacted: 1, quoted: 0, won: 1, lost: 0 });
  });

  it("filters by stage and by any words in the name, phone or email", () => {
    expect(filterLeads(leads, "won", "").map((lead) => lead.name)).toEqual(["Lee Navarro"]);
    expect(filterLeads(leads, "all", "sam okafor").length).toBe(1);
    expect(filterLeads(leads, "all", "7025551007").length).toBe(1);
    expect(filterLeads(leads, "all", "EXAMPLE.test").length).toBe(1);
    expect(filterLeads(leads, "new", "odd").length).toBe(1);
    expect(filterLeads(leads, "lost", "").length).toBe(0);
  });
});
