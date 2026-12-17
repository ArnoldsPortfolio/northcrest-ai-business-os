import { describe, expect, it } from "vitest";
import { currentStep, turnSteps } from "./activity";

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
