import { HOME_CHIPS } from "@/features/assistant/home/actions";

const CHIPS: Record<string, readonly string[]> = {
  "personal-assistant": HOME_CHIPS,
  "cs-voice-receptionist": ["What calls did you handle?", "Role-play a caller about a leak", "Any messages waiting?"],
  "sales-lead-follow-up": ["Which leads need a follow-up?", "Draft a quote check-in", "Any quotes waiting?"],
};

const PARENT: Record<string, string> = {
  "cs-voice-receptionist": "customer-service",
  "cs-follow-up": "customer-service",
  "cs-reviews": "customer-service",
  "sales-lead-follow-up": "sales",
  "sales-quotes": "sales",
  "sales-pipeline": "sales",
};

export function agentChips(agentKey: string): readonly string[] {
  return CHIPS[agentKey] ?? ["What can you do?", "What is on your desk?"];
}

export function chatHref(agentKey: string): string {
  if (agentKey === "personal-assistant") return "/";
  return `/agents/${encodeURIComponent(agentKey)}/chat`;
}

export function departmentFor(agentKey: string): string | null {
  return PARENT[agentKey] ?? null;
}
