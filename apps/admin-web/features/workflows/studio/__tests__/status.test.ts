import { describe, expect, it } from "vitest";
import { sectorColor } from "../sectors";
import { stepStatus } from "../status";

describe("workflow studio status", () => {
  it("gives every business sector its own color", () => {
    expect(sectorColor("Marketing")).not.toBe(sectorColor("Sales"));
    expect(sectorColor("Legal & Compliance")).toMatch(/^#/);
  });

  it("marks a live step running, a failed step red, and a waiting step amber", () => {
    const trace = { output: { trace: ["s", "n1"] }, status: "succeeded", steps: [] };
    expect(stepStatus("n1", [trace], true)).toBe("running");
    expect(stepStatus("n1", [trace], false)).toBe("idle");
    expect(stepStatus("n1", [{ status: "dead_letter", output: { trace: ["s", "n1"] }, steps: [] }], false)).toBe("error");
    expect(stepStatus("n1", [{ status: "waiting", output: { trace: ["n1"] }, steps: [] }], false)).toBe("waiting");
  });
});
