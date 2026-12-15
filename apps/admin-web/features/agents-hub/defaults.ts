import type { Personality } from "./types";

/** Product defaults from the persona record. The API is the source once a row exists. */
export const PERSONALITY_DEFAULTS: Record<string, Personality> = {
  "cs-voice-receptionist": {
    name: "Alex",
    roleSummary: "warm, efficient front desk",
    formality: 3,
    verbosity: 2,
    energy: 4,
    greeting: "Thanks for calling {business}, this is {name}. How can I help today?",
  },
  "personal-assistant": {
    name: "Assistant",
    roleSummary: "sharp chief of staff",
    formality: 3,
    verbosity: 1,
    energy: 2,
    greeting: "Top priority today: {item}.",
  },
  "sales-lead-follow-up": {
    name: "Sales",
    roleSummary: "persistent but personable closer",
    formality: 2,
    verbosity: 2,
    energy: 4,
    greeting: "Hi {contact}, just checking in on {subject}.",
  },
};

export function defaultPersonality(agentKey: string): Personality {
  return { ...(PERSONALITY_DEFAULTS[agentKey] ?? PERSONALITY_DEFAULTS["personal-assistant"]) };
}
