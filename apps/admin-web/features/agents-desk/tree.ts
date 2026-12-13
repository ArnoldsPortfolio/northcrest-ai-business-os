import type { AgentCatalogResponse, DeskAgent } from "@/features/assistant/types";

export type AgentRow = {
  key: string;
  name: string;
  enabled: boolean;
  depth: number;
  folder: boolean;
};

/** Personal assistant first, then each department. Sub-agents appear only while that folder is open. */
export function agentRows(catalog: AgentCatalogResponse, expanded: ReadonlySet<string> = new Set()): AgentRow[] {
  const rows: AgentRow[] = [rowFor(catalog.personal, 0, false, true)];
  for (const department of catalog.departments) {
    const children = department.subagents ?? [];
    rows.push(rowFor(department, 0, children.length > 0, department.enabled));
    if (!expanded.has(department.key)) continue;
    for (const child of children) {
      rows.push(rowFor(child, 1, false, department.enabled));
    }
  }
  return rows;
}

export function departmentKeys(catalog: AgentCatalogResponse): string[] {
  return catalog.departments.map((department) => department.key);
}

export function toggleFolder(expanded: ReadonlySet<string>, key: string): Set<string> {
  const next = new Set(expanded);
  if (next.has(key)) next.delete(key);
  else next.add(key);
  return next;
}

export function parentKey(catalog: AgentCatalogResponse, agentKey: string): string | null {
  for (const department of catalog.departments) {
    const child = (department.subagents ?? []).find((item) => item.key === agentKey);
    if (child) return department.key;
  }
  return null;
}

export function findAgent(catalog: AgentCatalogResponse, agentKey: string): AgentRow | null {
  if (catalog.personal.key === agentKey) return rowFor(catalog.personal, 0, false, true);
  for (const department of catalog.departments) {
    if (department.key === agentKey) return rowFor(department, 0, (department.subagents ?? []).length > 0, department.enabled);
    const child = childRow(department, agentKey);
    if (child) return child;
  }
  return null;
}

function childRow(department: DeskAgent, agentKey: string): AgentRow | null {
  const child = (department.subagents ?? []).find((item) => item.key === agentKey);
  if (!child) return null;
  return rowFor(child, 1, false, department.enabled);
}

function rowFor(agent: DeskAgent, depth: number, folder: boolean, enabled: boolean): AgentRow {
  return { key: agent.key, name: agent.name, enabled, depth, folder };
}
