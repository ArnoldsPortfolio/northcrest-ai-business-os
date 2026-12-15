import type { OrbAgent } from "@/components/agent-orb/orb";

export type HubAgent = {
  key: string;
  orb: OrbAgent;
  title: string;
  blurb: string;
};

export const HUB_AGENTS: HubAgent[] = [
  {
    key: "cs-voice-receptionist",
    orb: "receptionist",
    title: "Voice Receptionist",
    blurb: "Answers the phone and takes a clear message.",
  },
  {
    key: "personal-assistant",
    orb: "assistant",
    title: "Personal Assistant",
    blurb: "Keeps the owner's day in order.",
  },
  {
    key: "sales-lead-follow-up",
    orb: "sales",
    title: "Sales Follow-up",
    blurb: "Checks in on open quotes after a grant exists.",
  },
];

export function hubAgent(key: string): HubAgent | null {
  return HUB_AGENTS.find((agent) => agent.key === key) ?? null;
}
