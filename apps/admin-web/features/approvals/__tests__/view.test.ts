import { describe, expect, it } from "vitest";
import { agentLabel, approvalLabel, changedFields, daysLeft, editableFields, levelLabel, ruleLabel, stateLabel, stateTone } from "../view";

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

describe("approval waits and standing rules", () => {
  it("counts the days left and never goes below zero", () => {
    const now = new Date("2026-12-29T12:00:00Z");
    expect(daysLeft("2027-01-28T12:00:00Z", now)).toBe(30);
    expect(daysLeft("2026-12-30T00:00:00Z", now)).toBe(1);
    expect(daysLeft("2026-12-01T00:00:00Z", now)).toBe(0);
    expect(daysLeft(undefined, now)).toBeNull();
    expect(daysLeft("nonsense", now)).toBeNull();
  });

  it("names a rule in plain words, with its cap for money", () => {
    expect(ruleLabel({ kind: "create_task", max_amount: null })).toBe("Creating tasks");
    expect(ruleLabel({ kind: "create_quote", max_amount: "1500.00" })).toBe("Drafting quotes up to $1,500");
    expect(ruleLabel({ kind: "mystery_kind", max_amount: null })).toBe("mystery kind");
  });
});
