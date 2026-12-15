import type { AssistantPort } from "@/features/assistant/ports";
import { departmentFor } from "./chips";

/** Turns the parent department on so the existing gate allows this agent's thread. */
export async function prepareAgentChat(port: AssistantPort, agentKey: string): Promise<void> {
  const parent = departmentFor(agentKey);
  if (!parent) return;
  const catalog = await port.agents();
  const enabled = catalog.departments.filter((row) => row.enabled).map((row) => row.key);
  if (enabled.includes(parent)) return;
  await port.saveDepartments([...enabled, parent]);
}
