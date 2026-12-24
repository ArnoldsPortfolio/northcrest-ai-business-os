import type { OrbAgent } from "@/components/agent-orb/orb";

export type HubAgent = {
  key: string;
  orb: OrbAgent | null;
  title: string;
  blurb: string;
  /** A slot on the list with nothing behind it yet: no chat, no orb art. */
  placeholder?: boolean;
};

export const HUB_AGENTS: HubAgent[] = [
  {
    key: "personal-assistant",
    orb: "assistant",
    title: "Personal Assistant Agent",
    blurb: "Keeps the owner's day in order.",
  },
  {
    key: "marketing-agent",
    orb: null,
    title: "Marketing Agent",
    blurb: "On the way. Your Personal Assistant covers this for now.",
    placeholder: true,
  },
  {
    key: "sales-lead-follow-up",
    orb: "sales",
    title: "Sales Agent",
    blurb: "Checks in on open quotes after a grant exists.",
  },
  {
    key: "finance-agent",
    orb: null,
    title: "Finance Agent",
    blurb: "On the way. Your Personal Assistant covers this for now.",
    placeholder: true,
  },
  {
    key: "operations-agent",
    orb: null,
    title: "Operations Agent",
    blurb: "On the way. Your Personal Assistant covers this for now.",
    placeholder: true,
  },
];

/** The agents that have a chat behind them. */
export const LIVE_AGENTS = HUB_AGENTS.filter((agent) => !agent.placeholder);

export function hubAgent(key: string): HubAgent | null {
  return LIVE_AGENTS.find((agent) => agent.key === key) ?? null;
}
