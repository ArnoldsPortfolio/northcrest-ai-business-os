import type { AgentCatalogResponse } from "@/features/assistant/types";

export type AgentRow = { key: string; name: string; enabled: boolean; depth: number };

/** Personal assistant first, then each enabled-or-not department and its sub-agents. */
export function agentRows(catalog: AgentCatalogResponse): AgentRow[] {
  const rows: AgentRow[] = [{ key: catalog.personal.key, name: catalog.personal.name, enabled: true, depth: 0 }];
  for (const department of catalog.departments) {
    rows.push({ key: department.key, name: department.name, enabled: department.enabled, depth: 0 });
    for (const child of department.subagents ?? []) {
      rows.push({ key: child.key, name: child.name, enabled: department.enabled, depth: 1 });
    }
  }
  return rows;
}

export function departmentKeys(catalog: AgentCatalogResponse): string[] {
  return catalog.departments.map((department) => department.key);
}
