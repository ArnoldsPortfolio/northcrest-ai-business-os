import { HOME_CHIPS } from "@/features/assistant/home/actions";

const CHIPS: Record<string, readonly string[]> = {
  "personal-assistant": HOME_CHIPS,
  "sales-lead-follow-up": ["List the leads that need a follow-up", "Draft a quote check-in", "Show the quotes waiting"],
};

const PARENT: Record<string, string> = {
  "cs-follow-up": "customer-service",
  "cs-reviews": "customer-service",
  "sales-lead-follow-up": "sales",
  "sales-quotes": "sales",
  "sales-pipeline": "sales",
};

const DEPARTMENT_NAME: Record<string, string> = {
  "customer-service": "Customer Service",
  sales: "Sales",
  marketing: "Marketing",
  operations: "Operations",
  finance: "Finance",
};

/** Reviews and the old Voice Receptionist desk chat are not offered. Phone receptionist settings stay in Settings. */
const HIDDEN_CHATS = new Set(["cs-reviews", "reviews", "cs-voice-receptionist"]);

export function agentChips(agentKey: string): readonly string[] {
  if (HIDDEN_CHATS.has(agentKey)) return [];
  return CHIPS[agentKey] ?? ["Show what you can do", "Show what is on your desk"];
}

export function chatHref(agentKey: string): string {
  if (HIDDEN_CHATS.has(agentKey)) return "/agents";
  if (agentKey === "personal-assistant" || agentKey === "assistant") return "/";
  return `/agents/${encodeURIComponent(agentKey)}/chat`;
}

export function hiddenChat(agentKey: string): boolean {
  return HIDDEN_CHATS.has(agentKey);
}

export function departmentName(key: string): string {
  return DEPARTMENT_NAME[key] ?? key;
}

export function departmentFor(agentKey: string): string | null {
  return PARENT[agentKey] ?? null;
}
