import type { ThreadSummary } from "@/features/assistant/types";
import { describe, expect, it } from "vitest";
import { cleanedTitle, conversationsForAgent, formatChatTime, historyTitle } from "../history";

const threads: ThreadSummary[] = [
  { id: "older", title: "Invoice", channel: "text", updatedAt: "2026-12-11T18:30:00.000Z", agentKey: "personal-assistant" },
  { id: "sales", title: "Open quotes", channel: "text", updatedAt: "2026-12-12T15:00:00.000Z", agentKey: "sales-quotes" },
  { id: "newer", title: "", channel: "text", updatedAt: "2026-12-12T16:00:00.000Z", agentKey: "personal-assistant" },
];

describe("chat history", () => {
  it("lists one agent's chats newest first and names a blank title", () => {
    const rows = conversationsForAgent(threads, "personal-assistant");
    expect(rows.map((row) => row.id)).toEqual(["newer", "older"]);
    expect(historyTitle("")).toBe("New chat");
    expect(historyTitle("  Lead check  ")).toBe("Lead check");
  });

  it("formats the updated time and rejects an empty rename", () => {
    expect(formatChatTime("2026-12-12T15:00:00.000Z")).toContain("Dec");
    expect(formatChatTime(null)).toBe("");
    expect(cleanedTitle("   ")).toBeNull();
    expect(cleanedTitle("Lead check")).toBe("Lead check");
  });
});
