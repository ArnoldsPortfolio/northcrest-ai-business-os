import { describe, expect, it } from "vitest";
import { clampStep, tourSteps } from "./tour";

describe("guided tour", () => {
  it("shows each role only places it can open", () => {
    const owner = tourSteps("owner").map((step) => step.id);
    expect(owner).toEqual(["assistant", "sales", "customers", "calendar", "invoices", "marketing", "phone", "setup"]);
    const tech = tourSteps("technician").map((step) => step.id);
    expect(tech).toEqual(["assistant", "calendar"]);
    expect(tourSteps("dispatcher").map((step) => step.id)).not.toContain("marketing");
  });
  it("never leaves the step list", () => {
    expect(clampStep(-3, 5)).toBe(0);
    expect(clampStep(9, 5)).toBe(4);
    expect(clampStep(2, 0)).toBe(0);
  });
});
