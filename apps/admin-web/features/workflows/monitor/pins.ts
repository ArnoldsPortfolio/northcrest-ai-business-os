export type ListedWorkflow = { id: string; name: string; status: string; revision: number };

export type MainAgent = { key: string; title: string };

export const MAIN_AGENTS: MainAgent[] = [
  { key: "cs-voice-receptionist", title: "Receptionist Agent" },
  { key: "personal-assistant", title: "Personal Assistant Agent" },
  { key: "sales-lead-follow-up", title: "Sales Agent" },
];

const WORKFLOW_NAMES: Record<string, string[]> = {
  "cs-voice-receptionist": ["Receptionist Agent", "Voice Receptionist"],
  "personal-assistant": ["Personal Assistant Agent"],
  "sales-lead-follow-up": ["Sales Agent", "Sales Follow-up", "Lead Follow-up"],
};

export type Pinned =
  | { key: string; title: string; available: false }
  | { key: string; title: string; available: true; href: string }
  | { key: string; title: string; available: true; workflow: ListedWorkflow };

export function arrangeWorkflows(items: ListedWorkflow[]): { pinned: Pinned[]; rest: ListedWorkflow[] } {
  const used = new Set<string>();
  const pinned = MAIN_AGENTS.map((agent) => pinOne(agent, items, used));
  return { pinned, rest: items.filter((item) => !used.has(item.id)) };
}

function pinOne(agent: MainAgent, items: ListedWorkflow[], used: Set<string>): Pinned {
  if (agent.key === "personal-assistant") return { key: agent.key, title: agent.title, available: true, href: "/" };
  const names = new Set(WORKFLOW_NAMES[agent.key] ?? [agent.title]);
  const found = items.find((item) => !used.has(item.id) && names.has(item.name));
  if (!found) return { key: agent.key, title: agent.title, available: false };
  used.add(found.id);
  return { key: agent.key, title: agent.title, available: true, workflow: found };
}
