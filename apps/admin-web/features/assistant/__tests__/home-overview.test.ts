import { describe, expect, it } from "vitest";
import { agoLabel, barWidth, goalLine, moneyText, parseGoal, sourceLabel, whenLabel } from "../home/overview";

describe("home overview helpers", () => {
  it("formats money and keeps the bar in range", () => {
    expect(moneyText("18450.00")).toBe("$18,450");
    expect(moneyText(null)).toBe("not recorded");
    expect(barWidth(37)).toBe(37);
    expect(barWidth(240)).toBe(100);
    expect(barWidth(-5)).toBe(0);
    expect(barWidth(null)).toBe(0);
  });
  it("words the goal line", () => {
    expect(goalLine({ revenue: "0", sales: 0, new_leads: 0, goal: null, percent_of_goal: null })).toBe("No monthly goal yet");
    expect(goalLine({ revenue: "100", sales: 1, new_leads: 1, goal: "50000.00", percent_of_goal: 0 })).toBe("0% of the $50,000 goal");
  });
  it("labels times and sources", () => {
    const now = new Date(2026, 11, 18, 9, 0);
    expect(whenLabel(new Date(2026, 11, 18, 13, 0).toISOString(), now)).toMatch(/^Today /);
    expect(whenLabel(new Date(2026, 11, 19, 13, 0).toISOString(), now)).toMatch(/^Tomorrow /);
    expect(agoLabel(new Date(2026, 11, 18, 8, 30).toISOString(), now)).toBe("30 min ago");
    expect(agoLabel(new Date(2026, 11, 18, 9, 0).toISOString(), now)).toBe("just now");
    expect(sourceLabel("google_ads")).toBe("Google ads");
    expect(sourceLabel("")).toBe("Direct");
  });
  it("accepts only usable goals", () => {
    expect(parseGoal("$50,000")).toBe(50000);
    expect(parseGoal("0")).toBeNull();
    expect(parseGoal("lots")).toBeNull();
  });
});
