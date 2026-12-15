import type { AgentCatalogResponse } from "@/features/assistant/types";
import { departmentFor, departmentName } from "./chips";

export type DepartmentGate = { key: string; name: string; enabled: boolean };

/** Reads whether the parent department is on. Opening a chat does not turn it on. */
export function readDepartmentGate(catalog: AgentCatalogResponse, agentKey: string): DepartmentGate | null {
  const parent = departmentFor(agentKey);
  if (!parent) return null;
  const row = catalog.departments.find((department) => department.key === parent);
  return { key: parent, name: row?.name || departmentName(parent), enabled: Boolean(row?.enabled) };
}

export function canEnableDepartment(role: string): boolean {
  return role === "owner" || role === "admin";
}
