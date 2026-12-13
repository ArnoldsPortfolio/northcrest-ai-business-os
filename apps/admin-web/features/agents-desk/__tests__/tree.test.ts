import type { AgentCatalogResponse } from "@/features/assistant/types";
import { describe, expect, it } from "vitest";
import { agentRows, departmentKeys, findAgent, parentKey, toggleFolder } from "../tree";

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

describe("agent folders", () => {
  it("keeps the personal assistant first and hides sub-agents until the department is open", () => {
    const closed = agentRows(catalog);
    expect(closed.map((row) => row.key)).toEqual(["personal-assistant", "sales", "finance"]);
    expect(closed.find((row) => row.key === "sales")?.folder).toBe(true);
    expect(closed.some((row) => row.key === "sales-quotes")).toBe(false);

    const open = agentRows(catalog, new Set(["sales"]));
    expect(open.map((row) => row.key)).toEqual(["personal-assistant", "sales", "sales-quotes", "finance"]);
    expect(open.find((row) => row.key === "sales-quotes")?.depth).toBe(1);
    expect(open.find((row) => row.key === "fin-expenses")).toBeUndefined();
    expect(departmentKeys(catalog)).toEqual(["sales", "finance"]);
  });

  it("opens and closes one folder without dropping the others", () => {
    const opened = toggleFolder(new Set(["sales"]), "finance");
    expect([...opened].sort()).toEqual(["finance", "sales"]);
    const closed = toggleFolder(opened, "sales");
    expect([...closed]).toEqual(["finance"]);
  });

  it("finds a sub-agent under its department and marks it with that department's access", () => {
    expect(parentKey(catalog, "sales-quotes")).toBe("sales");
    expect(parentKey(catalog, "personal-assistant")).toBeNull();
    expect(findAgent(catalog, "fin-expenses")?.enabled).toBe(false);
    expect(findAgent(catalog, "personal-assistant")?.name).toBe("Personal Assistant Agent");
  });
});
