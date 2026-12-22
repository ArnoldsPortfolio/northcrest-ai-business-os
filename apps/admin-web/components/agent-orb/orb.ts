/** Which mascot, and how it is moving. No drawing here. */

export type OrbAgent = "assistant" | "sales";

export type OrbState = "idle" | "listening" | "speaking";

export type OrbSize = 24 | 40 | 56 | 96;

const ORBS: Record<OrbAgent, { label: string; src: string }> = {
  assistant: { label: "Personal Assistant Agent", src: "/agents/assistant-orb.svg" },
  sales: { label: "Sales Agent", src: "/agents/sales-orb.svg" },
};

const STATE_WORD: Record<OrbState, string> = {
  idle: "idle",
  listening: "listening",
  speaking: "speaking",
};

const BY_KEY: Record<string, OrbAgent> = {
  "personal-assistant": "assistant",
  "sales-lead-follow-up": "sales",
  follow_up: "sales",
};

export function orbAsset(agent: OrbAgent): string {
  return ORBS[agent].src;
}

export function orbLabel(agent: OrbAgent, state: OrbState): string {
  return `${ORBS[agent].label}, ${STATE_WORD[state]}`;
}

/** Speaking wins over listening. Otherwise the orb sits still. */
export function orbStateFrom(listening: boolean, speaking: boolean): OrbState {
  if (speaking) return "speaking";
  if (listening) return "listening";
  return "idle";
}

/** Desk agents with a mascot. The phone receptionist is not one of them. */
export function orbForAgentKey(key: string | null | undefined): OrbAgent | null {
  if (!key) return null;
  return BY_KEY[key] ?? null;
}
