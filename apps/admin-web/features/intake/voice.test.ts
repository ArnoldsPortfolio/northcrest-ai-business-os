import { describe, expect, it } from "vitest";
import { daysLabel, outcomeLabel, toggleDay } from "./voice";

describe("voice settings helpers", () => {
  it("adds and removes a day, keeping order", () => {
    expect(toggleDay("1,2,3", "5")).toBe("1,2,3,5");
    expect(toggleDay("1,2,3", "2")).toBe("1,3");
  });
  it("names days and outcomes in plain words", () => {
    expect(daysLabel("1,5")).toBe("Mon, Fri");
    expect(daysLabel("")).toBe("none");
    expect(outcomeLabel("lead_saved")).toBe("Saved as a lead");
  });
});
