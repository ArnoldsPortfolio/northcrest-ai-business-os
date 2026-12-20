import { describe, expect, it } from "vitest";
import { finishedSteps, turnSteps } from "./activity";

describe("finished step log", () => {
  it("keeps a collapsible log after the turn ends", () => {
    const tools = [{ id: "t1", label: "Checking appointments", state: "done" as const }];
    expect(turnSteps({ tools, sending: false, hasText: false, waitingApproval: false, failed: false })).toEqual([]);
    const kept = finishedSteps(tools);
    expect(kept.map((step) => step.id)).toEqual(["received", "thinking", "t1", "writing"]);
    expect(kept.every((step) => step.state === "done")).toBe(true);
  });

  it("still keeps a reasoning log when the turn ran no named tools", () => {
    const kept = finishedSteps([]);
    expect(kept.map((step) => step.id)).toEqual(["received", "thinking", "reason", "writing"]);
  });
});
