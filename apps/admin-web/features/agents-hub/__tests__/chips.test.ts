import type { AgentCatalogResponse } from "@/features/assistant/types";
import { oneReply } from "@/features/assistant/view-models";
import { describe, expect, it } from "vitest";
import { agentChips, chatHref, departmentFor } from "../chips";
import { draftFromReply } from "../drafts";
import { readDepartmentGate } from "../open-chat";

describe("agent chats", () => {
  it("keeps the personal assistant on home and gives the others their own route", () => {
    expect(chatHref("personal-assistant")).toBe("/");
    expect(chatHref("assistant")).toBe("/");
    expect(chatHref("cs-voice-receptionist")).toBe("/agents/cs-voice-receptionist/chat");
    expect(chatHref("sales-lead-follow-up")).toBe("/agents/sales-lead-follow-up/chat");
  });

  it("offers receptionist and sales chips and a default for a plain agent", () => {
    expect(agentChips("cs-voice-receptionist").join(" ")).toContain("Role-play");
    expect(agentChips("sales-lead-follow-up").join(" ")).toContain("Draft");
    expect(chatHref("cs-reviews")).toBe("/agents");
    expect(chatHref("reviews")).toBe("/agents");
    expect(agentChips("cs-reviews")).toEqual([]);
    expect(departmentFor("sales-lead-follow-up")).toBe("sales");
    expect(departmentFor("personal-assistant")).toBeNull();
  });

  it("reads a department gate without turning it on", () => {
    const catalog = {
      personal: {
        key: "personal-assistant",
        name: "Personal Assistant",
        kind: "personal",
        department: null,
        enabled: true,
        voice: "Hailey",
        tools: [],
      },
      departments: [{ key: "sales", name: "Sales", kind: "department", department: "sales", enabled: false, voice: "Hailey", tools: [] }],
    } as AgentCatalogResponse;
    expect(readDepartmentGate(catalog, "sales-lead-follow-up")).toEqual({ key: "sales", name: "Sales", enabled: false });
    expect(readDepartmentGate(catalog, "personal-assistant")).toBeNull();
  });

  it("keeps one copy of a repeated question and reply", () => {
    const pair = [
      { id: "o1", role: "owner" as const, modality: "text" as const, body: "What calls did you handle?", model: null },
      { id: "a1", role: "assistant" as const, modality: "text" as const, body: "This is Alex.", model: "harness" },
    ];
    const shown = oneReply([...pair, { ...pair[0], id: "o2" }, { ...pair[1], id: "a2" }]);
    expect(shown.map((message) => message.id)).toEqual(["o1", "a1"]);
  });

  it("finds the draft sentence and leaves a normal reply alone", () => {
    const draft = draftFromReply("This is Sales. Draft: Hi, just checking in. Nothing is sent until you confirm.");
    expect(draft?.body).toBe("Hi, just checking in.");
    expect(draftFromReply("This is Alex.")).toBeNull();
  });
});

describe("agent list order", () => {
  it("lists the five agents in order, with no receptionist and placeholders for the rest", async () => {
    const { HUB_AGENTS } = await import("../agents");
    expect(HUB_AGENTS.map((agent) => agent.title)).toEqual([
      "Personal Assistant Agent",
      "Marketing Agent",
      "Sales Agent",
      "Finance Agent",
      "Operations Agent",
    ]);
    expect(HUB_AGENTS.filter((agent) => agent.placeholder).map((agent) => agent.title)).toEqual([
      "Marketing Agent",
      "Finance Agent",
      "Operations Agent",
    ]);
  });
});
