import { describe, expect, it } from "vitest";
import { noSoundHint, stripHeights } from "../listen/strip";

describe("mic strip", () => {
  it("stays low when silent and rises with sound", () => {
    const quiet = stripHeights([0, 0, 0, 0, 0], 24);
    const loud = stripHeights([0.9, 0.9, 0.9, 0.9, 0.9], 24);
    expect(quiet).toHaveLength(24);
    expect(Math.max(...quiet)).toBeCloseTo(0.1);
    expect(Math.min(...loud)).toBeGreaterThan(0.6);
  });
  it("handles empty input and stays within 0..1", () => {
    for (const h of [...stripHeights([], 8), ...stripHeights([5, -2], 8, 3)]) {
      expect(h).toBeGreaterThanOrEqual(0.1);
      expect(h).toBeLessThanOrEqual(1);
    }
  });
  it("warns after quiet seconds", () => {
    expect(noSoundHint(1000)).toBeNull();
    expect(noSoundHint(3500)).toMatch(/speak up/);
    expect(noSoundHint(7000)).toMatch(/No sound/);
  });
});
