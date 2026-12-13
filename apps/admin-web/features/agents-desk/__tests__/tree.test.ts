import type { AgentCatalogResponse } from "@/features/assistant/types";
import { describe, expect, it } from "vitest";
import { agentRows, departmentKeys } from "../tree";

const catalog: AgentCatalogResponse = {
  personal: {
    key: "personal-assistant",
    name: "Personal Assistant Agent",
    kind: "personal",
    department: null,
    enabled: true,
    voice: "Hailey",
    tools: [],
  },
  departments: [
    {
      key: "sales",
      name: "Sales",
      kind: "department",
      department: "sales",
      enabled: true,
      voice: "Hailey",
      tools: [],
      subagents: [{ key: "sales-quotes", name: "Quotes", kind: "sub", department: "sales", enabled: true, voice: "Hailey", tools: [] }],
    },
    {
      key: "finance",
      name: "Finance",
      kind: "department",
      department: "finance",
      enabled: false,
      voice: "Hailey",
      tools: [],
      subagents: [
        { key: "fin-expenses", name: "Expenses", kind: "sub", department: "finance", enabled: false, voice: "Hailey", tools: [] },
      ],
    },
  ],
};

describe("agent rows", () => {
  it("puts the personal assistant first and nests sub-agents under the department", () => {
    const rows = agentRows(catalog);
    expect(rows.map((row) => row.key)).toEqual(["personal-assistant", "sales", "sales-quotes", "finance", "fin-expenses"]);
    expect(rows.find((row) => row.key === "sales-quotes")?.depth).toBe(1);
    expect(rows.find((row) => row.key === "fin-expenses")?.enabled).toBe(false);
    expect(departmentKeys(catalog)).toEqual(["sales", "finance"]);
  });
});
