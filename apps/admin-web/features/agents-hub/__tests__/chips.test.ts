import { describe, expect, it } from "vitest";
import { agentChips, chatHref, departmentFor } from "../chips";

describe("agent chats", () => {
  it("keeps the personal assistant on home and gives the others their own route", () => {
    expect(chatHref("personal-assistant")).toBe("/");
    expect(chatHref("cs-voice-receptionist")).toBe("/agents/cs-voice-receptionist/chat");
    expect(chatHref("sales-lead-follow-up")).toBe("/agents/sales-lead-follow-up/chat");
  });

  it("offers receptionist and sales chips and a default for a plain agent", () => {
    expect(agentChips("cs-voice-receptionist").join(" ")).toContain("Role-play");
    expect(agentChips("sales-lead-follow-up").join(" ")).toContain("Draft");
    expect(agentChips("cs-reviews")).toContain("What can you do?");
    expect(departmentFor("sales-lead-follow-up")).toBe("sales");
    expect(departmentFor("personal-assistant")).toBeNull();
  });
});
