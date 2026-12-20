import { describe, expect, it } from "vitest";
import { cleanStepLabel, currentStep, finishedSteps, turnSteps } from "./activity";

const idle = { sending: false, hasText: false, waitingApproval: false, failed: false };

describe("agent activity", () => {
  it("shows nothing when nothing is happening", () => {
    expect(turnSteps(idle)).toEqual([]);
  });

  it("is thinking until the first words arrive, then writing", () => {
    const thinking = turnSteps({ ...idle, sending: true });
    expect(currentStep(thinking)?.id).toBe("thinking");
    const writing = turnSteps({ ...idle, sending: true, hasText: true });
    expect(currentStep(writing)?.id).toBe("writing");
    expect(writing.find((step) => step.id === "thinking")?.state).toBe("done");
  });

  it("never leaves the thinking step active once text is streaming", () => {
    const steps = turnSteps({ ...idle, sending: true, hasText: true });
    expect(steps.filter((step) => step.state === "active")).toHaveLength(1);
  });

  it("waits for approval only when an action is proposed", () => {
    expect(currentStep(turnSteps({ ...idle, waitingApproval: true }))?.label).toBe("Waiting for your approval");
  });
});

describe("turnSteps with real lookups", () => {
  const lookup = (state: "active" | "done") => [{ id: "t1", label: "Counting open work", state }] as const;

  it("shows the running lookup as the current step", () => {
    const steps = turnSteps({ tools: [...lookup("active")], sending: true, hasText: false, waitingApproval: false, failed: false });
    expect(currentStep(steps)?.label).toBe("Counting open work");
  });

  it("goes back to writing once every lookup is done", () => {
    const steps = turnSteps({ tools: [...lookup("done")], sending: true, hasText: false, waitingApproval: false, failed: false });
    expect(currentStep(steps)?.id).toBe("writing");
  });

  it("adds no lookups when there are none", () => {
    const steps = turnSteps({ sending: true, hasText: false, waitingApproval: false, failed: false });
    expect(steps.map((step) => step.id)).toEqual(["received", "thinking", "writing"]);
  });

  it("replaces raw reasoning sentences with a clean step label", () => {
    expect(cleanStepLabel("I will add Marcus Vance and then draft the quote.")).toBe("Working through the request");
    const steps = finishedSteps([{ id: "plan-0", label: "I will add Marcus now and then draft", state: "done" }]);
    expect(steps.some((step) => step.label.includes("I will add"))).toBe(false);
    expect(steps.some((step) => step.label === "Working through the request")).toBe(true);
  });
});
