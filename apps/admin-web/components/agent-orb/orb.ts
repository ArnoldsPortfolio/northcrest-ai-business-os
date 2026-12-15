/** Which mascot, and how it is moving. No drawing here. */

export type OrbAgent = "receptionist" | "assistant" | "sales";

export type OrbState = "idle" | "listening" | "speaking";

export type OrbSize = 24 | 40 | 96;

const ORBS: Record<OrbAgent, { label: string; src: string }> = {
  receptionist: { label: "Voice Receptionist", src: "/agents/receptionist-orb.svg" },
  assistant: { label: "Personal Assistant Agent", src: "/agents/assistant-orb.svg" },
  sales: { label: "Sales Follow-up Agent", src: "/agents/sales-orb.svg" },
};

const STATE_WORD: Record<OrbState, string> = {
  idle: "idle",
  listening: "listening",
  speaking: "speaking",
};

const BY_KEY: Record<string, OrbAgent> = {
  "personal-assistant": "assistant",
  "cs-voice-receptionist": "receptionist",
  voice: "receptionist",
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

/** The three product agents. Other keys have no mascot yet. */
export function orbForAgentKey(key: string | null | undefined): OrbAgent | null {
  if (!key) return null;
  return BY_KEY[key] ?? null;
}
