import { api } from "@/lib/api";
import type { TeamChannel, TeamMessage, TeamPerson } from "./types";

export type ChannelDesk = { channels: TeamChannel[]; people: TeamPerson[] };

export function explain(error: unknown): string {
  const raw = error instanceof Error ? error.message : "";
  try {
    const parsed = JSON.parse(raw) as { detail?: string };
    if (typeof parsed.detail === "string" && parsed.detail) return parsed.detail;
  } catch {
    // The body was not JSON.
  }
  return raw || "Something went wrong.";
}

export function loadChannels(): Promise<ChannelDesk> {
  return api<ChannelDesk>("/v1/team/channels");
}

export function loadMessages(entityType: string, entityId: string): Promise<{ messages: TeamMessage[] }> {
  return api(`/v1/team/threads/${entityType}/${entityId}/messages`);
}

export function postMessage(entityType: string, entityId: string, body: string): Promise<{ message: TeamMessage }> {
  return api(`/v1/team/threads/${entityType}/${entityId}/messages`, { method: "POST", body: JSON.stringify({ body }) });
}

export function saveSmsFallback(
  memberId: string,
  phone: string,
  enabled: boolean,
): Promise<{ id: string; phone: string; sms_fallback_enabled: boolean }> {
  return api(`/v1/team/members/${memberId}/sms-fallback`, {
    method: "PUT",
    body: JSON.stringify({ phone, sms_fallback_enabled: enabled }),
  });
}

export function createChannel(name: string): Promise<TeamChannel> {
  return api("/v1/team/channels", { method: "POST", body: JSON.stringify({ name }) });
}
