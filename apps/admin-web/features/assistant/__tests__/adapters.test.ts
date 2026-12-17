import { describe, expect, it, vi } from "vitest";
import { canUseAssistant } from "../access";
import { ApiAssistantAdapter, type RequestFn } from "../adapters/api-assistant-adapter";
import { MockAssistantAdapter } from "../adapters/mock-assistant-adapter";
import type { Suggestion } from "../types";
import { appendTurn, gateNote, loadAssistant, moneyLabel } from "../view-models";

describe("assistant access", () => {
  it("lets every desk role open the chat", () => {
    expect(canUseAssistant("owner")).toBe(true);
    expect(canUseAssistant("admin")).toBe(true);
    expect(canUseAssistant("dispatcher")).toBe(true);
    expect(canUseAssistant("technician")).toBe(true);
    expect(canUseAssistant("platform_admin")).toBe(true);
    expect(canUseAssistant("guest")).toBe(false);
  });
});

describe("assistant view models", () => {
  it("formats money and the approval note", () => {
    expect(moneyLabel("6800.00")).toBe("$6,800.00");
    expect(moneyLabel(null)).toBeNull();
    const suggestion = { gateKind: "human_interrupt" } as Suggestion;
    expect(gateNote(suggestion)).toBe("Needs your approval before anything changes.");
    expect(gateNote({ ...suggestion, gateKind: "none" })).toBeNull();
  });

  it("appends the owner line and the reply", () => {
    const detail = {
      thread: { id: "thread-1", title: "", channel: "text", updatedAt: null },
      messages: [],
    };
    const next = appendTurn(detail, "Hello", {
      reply: { id: "reply-1", role: "assistant", modality: "text", body: "Open leads: 2.", model: "mock" },
      suggestions: [],
      memoriesProposed: [],
      mode: "mock",
    });
    expect(next.messages.map((message) => message.role)).toEqual(["owner", "assistant"]);
    expect(next.messages[1].body).toBe("Open leads: 2.");
    const again = appendTurn(next, "Hello", {
      reply: { id: "reply-2", role: "assistant", modality: "text", body: "Open leads: 2.", model: "mock" },
      suggestions: [],
      memoriesProposed: [],
      mode: "mock",
    });
    expect(again.messages).toHaveLength(2);
  });

  it("keeps the owner line that was already shown above the answer", () => {
    const detail = { thread: { id: "thread-1", title: "", channel: "text", updatedAt: null }, messages: [] };
    const sent = { id: "local-owner-1", role: "owner" as const, modality: "text" as const, body: "Hello", model: null };
    const next = appendTurn(
      detail,
      "Hello",
      {
        reply: { id: "r", role: "assistant", modality: "text", body: "Hi.", model: "mock" },
        suggestions: [],
        memoriesProposed: [],
        mode: "mock",
      },
      "text",
      sent,
    );
    expect(next.messages.map((message) => message.id)).toEqual(["local-owner-1", "r"]);
  });
});

describe("mock assistant adapter", () => {
  it("returns seeded Summit Peak data", async () => {
    const adapter = new MockAssistantAdapter();
    const status = await adapter.status();
    expect(status.mode).toBe("mock");
    expect(status.assistantName).toBe("Personal Assistant Agent");
    expect(status.model).toBe("gpt-6-luna");
    const suggestions = await adapter.listSuggestions();
    expect(suggestions[0].moneyImpactAmount).toBe("6800.00");
    const turn = await adapter.sendMessage("thread-summit", "What is waiting?");
    expect(turn.reply.body).toContain("6800.00");
    expect(turn.suggestions).toHaveLength(2);
    expect(turn.memoriesProposed).toEqual([]);
  });
});

describe("api assistant adapter", () => {
  it("maps status and a chat turn", async () => {
    const request = vi.fn(async (path: string, init?: RequestInit) => {
      if (path === "v1/assistant/status") {
        return {
          mode: "mock",
          model: "gpt-6-luna",
          voice_mode: "push_to_talk",
          open_suggestion_count: 1,
          assistant_name: "Personal Assistant Agent",
        };
      }
      if (path === "v1/assistant/threads" && init?.method === "POST") {
        return { id: "thread-1", title: "", channel: "text", updated_at: null };
      }
      if (path === "v1/assistant/threads" || path.startsWith("v1/assistant/threads?")) return { items: [] };
      if (path === "v1/assistant/suggestions") {
        return {
          items: [
            {
              id: "sug-1",
              title: "Review quote waiting for approval",
              reason: "Waiting",
              action_kind: "open_quote_review",
              gate_kind: "human_interrupt",
              money_impact_amount: "6800.00",
              status: "proposed",
              dedupe_key: "quote_needs_review:q1",
            },
          ],
        };
      }
      if (path.endsWith("/messages")) {
        return {
          reply: { id: "reply-1", role: "assistant", modality: "text", body: "Open leads: 2.", model: "mock" },
          suggestions: [],
          memories_proposed: [],
          mode: "mock",
        };
      }
      return { thread: { id: "thread-1", title: "", channel: "text", updated_at: null }, messages: [] };
    });
    const adapter = new ApiAssistantAdapter(request as RequestFn);
    expect(await adapter.status()).toMatchObject({ mode: "mock", voiceMode: "push_to_talk", assistantName: "Personal Assistant Agent" });
    const loaded = await loadAssistant(adapter);
    expect(loaded.detail.thread.id).toBe("thread-1");
    expect(loaded.suggestions[0].actionKind).toBe("open_quote_review");
    const turn = await adapter.sendMessage("thread-1", "Hello");
    expect(turn.reply.body).toBe("Open leads: 2.");
    expect(request).toHaveBeenCalledWith("v1/assistant/threads/thread-1/messages", {
      method: "POST",
      body: JSON.stringify({ text: "Hello", modality: "text" }),
    });
  });
});
