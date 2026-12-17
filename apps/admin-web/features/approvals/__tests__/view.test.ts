import { describe, expect, it } from "vitest";
import { agentLabel, approvalLabel, changedFields, editableFields, levelLabel, stateLabel, stateTone } from "../view";

describe("approvals view", () => {
  it("shows plain words for every state and level", () => {
    expect(stateLabel("awaiting_approval")).toBe("Waiting for you");
    expect(stateLabel("rejected")).toBe("Blocked");
    expect(stateLabel("nonsense")).toBe("Unknown");
    expect(levelLabel(4)).toBe("Your decision only");
    expect(levelLabel(9)).toBe("Unknown");
  });

  it("marks problems and waits so they stand out", () => {
    expect(stateTone("failed")).toBe("bad");
    expect(stateTone("rejected")).toBe("bad");
    expect(stateTone("completed")).toBe("good");
    expect(stateTone("awaiting_approval")).toBe("wait");
    expect(stateTone("canceled")).toBe("quiet");
  });

  it("names the agent and how the action was approved", () => {
    expect(agentLabel("personal_assistant")).toBe("Personal Assistant");
    expect(agentLabel("")).toBe("Assistant");
    expect(approvalLabel("owner_request")).toBe("You asked for it");
    expect(approvalLabel("blocked")).toBe("Not allowed");
  });

  it("offers only text and numbers for editing and sends only what changed", () => {
    const fields = editableFields({ title: "Call Val", minutes: 30, nested: { a: 1 }, flag: true });
    expect(fields).toEqual({ title: "Call Val", minutes: "30" });
    expect(changedFields(fields, { title: "Call Val now", minutes: "30" })).toEqual({ title: "Call Val now" });
    expect(changedFields(fields, fields)).toEqual({});
  });
});
