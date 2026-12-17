import { describe, expect, it } from "vitest";
import { agingRows, categoryLabel, money, renewalLabel } from "../view";

describe("insights view", () => {
  it("names categories and falls back to General", () => {
    expect(categoryLabel("complaint")).toBe("Unhappy customer");
    expect(categoryLabel("weird")).toBe("General");
  });

  it("formats money and fills missing aging buckets with zero", () => {
    expect(money(1234.5)).toBe("$1,235");
    expect(agingRows({ "1-30": 50 }).map((row) => row.amount)).toEqual([0, 50, 0, 0]);
  });

  it("words renewal dates plainly", () => {
    expect(renewalLabel(0)).toBe("Renews today");
    expect(renewalLabel(1)).toBe("Renews tomorrow");
    expect(renewalLabel(30)).toBe("Renews in 30 days");
  });
});
