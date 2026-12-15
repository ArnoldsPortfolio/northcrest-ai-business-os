import { describe, expect, it } from "vitest";
import { canvasHeadline, channelLabel, liveMark, ownerTitle, savedLine, stepCaption } from "./plain-labels";

describe("owner labels", () => {
  it("says what a draft and a practice run are", () => {
    expect(savedLine("draft", 1)).toBe("Not turned on · saved version 1");
    expect(canvasHeadline({ editing: false, version: 1, status: "draft", demo: true })).toBe(
      "Watching · Version 1 · Not turned on · Practice run",
    );
  });

  it("hides port names, F-codes, and dead-letter from an owner", () => {
    expect(channelLabel("EmailPort", false)).toBe("Email");
    expect(channelLabel("EmailPort", true)).toBe("EmailPort");
    expect(ownerTitle("IT: onboard a new client business (tenant)", false)).toBe("IT: onboard a new client business");
    expect(ownerTitle("Error handling, retry and dead-letter", false)).toBe("Error handling, retry and needs a person");
    expect(ownerTitle("→ F22 Human escalation", false)).toBe("Human escalation");
    expect(stepCaption("F2", "flow", false)).toBe("Job");
    expect(stepCaption("a1", "action", true)).toBe("a1 · action");
  });

  it("paints a node from its id, then from its catalog key", () => {
    expect(liveMark("n1", "F2", { n1: "running" })).toBe("running");
    expect(liveMark("missing", "F2", { F2: "failed" })).toBe("failed");
    expect(liveMark("n1", "F2", {})).toBeUndefined();
  });
});
