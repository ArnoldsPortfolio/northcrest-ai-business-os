import { describe, expect, it } from "vitest";
import { FLOOR, HEIGHT, WIDTH, areaPath, barWidth, hasData, linePath, measureOf, plot, shortDay, total } from "./chart";

const days = [
  { day: "2026-12-18", spend: "10.00", impressions: 1000, clicks: 20, leads: 0 },
  { day: "2026-12-19", spend: "40.00", impressions: 4000, clicks: 80, leads: 2 },
  { day: "2026-12-20", spend: "0.00", impressions: 0, clicks: 0, leads: 0 },
];

describe("meta ad charts", () => {
  it("reads spend as a number and the other measures as they are", () => {
    expect(measureOf(days[1], "spend")).toBe(40);
    expect(measureOf(days[1], "clicks")).toBe(80);
  });

  it("puts the biggest day at the top and zero on the floor", () => {
    const { plots, max } = plot(days, "spend");
    expect(max).toBe(40);
    expect(plots[1].y).toBeLessThan(plots[0].y);
    expect(plots[2].y).toBe(FLOOR);
    expect(plots[0].x).toBeLessThan(plots[2].x);
    expect(plots.every((item) => item.x >= 0 && item.x <= WIDTH && item.y >= 0 && item.y <= HEIGHT)).toBe(true);
  });

  it("keeps an all-zero series flat on the floor and handles a single day", () => {
    const flat = plot(
      days.map((item) => ({ ...item, leads: 0 })),
      "leads",
    );
    expect(flat.max).toBe(0);
    expect(new Set(flat.plots.map((item) => item.y))).toEqual(new Set([FLOOR]));
    const one = plot([days[1]], "clicks");
    expect(one.plots).toHaveLength(1);
    expect(one.plots[0].x).toBe(WIDTH / 2);
  });

  it("builds a line and a closed area", () => {
    const { plots } = plot(days, "clicks");
    expect(linePath(plots).startsWith("M")).toBe(true);
    expect(linePath(plots).match(/L/g)).toHaveLength(2);
    expect(areaPath(plots).endsWith("Z")).toBe(true);
    expect(areaPath([])).toBe("");
  });

  it("sizes bars to fit and totals a measure", () => {
    expect(barWidth(7)).toBe(18);
    expect(barWidth(90)).toBeGreaterThanOrEqual(1);
    expect(barWidth(90)).toBeLessThan(5);
    expect(total(days, "spend")).toBe(50);
    expect(total(days, "leads")).toBe(2);
  });

  it("labels days and knows when there is nothing to chart", () => {
    expect(shortDay("2026-12-05")).toBe("12/5");
    expect(hasData(days)).toBe(true);
    expect(hasData(days.map((item) => ({ ...item, spend: "0.00", impressions: 0, clicks: 0, leads: 0 })))).toBe(false);
    expect(hasData([])).toBe(false);
  });
});
