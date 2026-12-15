import { chatHref } from "@/features/agents-hub/chips";
import type { AgentMetric } from "@/features/metrics/types";
import { ALL_NAV } from "./nav";

export type PaletteEntry = { id: string; group: string; label: string; hint: string; href: string };

export function buildEntries(agents: AgentMetric[]): PaletteEntry[] {
  const pages = ALL_NAV.map((item) => ({ id: `page-${item.href}`, group: "Go to", label: item.label, hint: item.href, href: item.href }));
  const people = agents.map((agent) => ({
    id: `agent-${agent.agentKey}`,
    group: "Agents",
    label: agent.displayName,
    hint: agent.sector,
    href: chatHref(agent.agentKey),
  }));
  return [...pages, ...people];
}
