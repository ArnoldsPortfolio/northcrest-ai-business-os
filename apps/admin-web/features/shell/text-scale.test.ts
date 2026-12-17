import { describe, expect, it } from "vitest";
import { SCALE_MAX, SCALE_MIN, clampScale, readScale, scaleAfterKey } from "./text-scale";

describe("text scale", () => {
  it("steps up and down by a tenth and resets", () => {
    expect(scaleAfterKey("+", 1)).toBe(1.1);
    expect(scaleAfterKey("=", 1)).toBe(1.1);
    expect(scaleAfterKey("-", 1)).toBe(0.9);
    expect(scaleAfterKey("0", 1.4)).toBe(1);
    expect(scaleAfterKey("a", 1)).toBeNull();
  });

  it("never leaves the readable range", () => {
    expect(clampScale(5)).toBe(SCALE_MAX);
    expect(clampScale(0.1)).toBe(SCALE_MIN);
    expect(scaleAfterKey("+", SCALE_MAX)).toBe(SCALE_MAX);
    expect(scaleAfterKey("-", SCALE_MIN)).toBe(SCALE_MIN);
  });

  it("reads a saved value and ignores junk", () => {
    expect(readScale({ getItem: () => "1.3" })).toBe(1.3);
    expect(readScale({ getItem: () => "abc" })).toBe(1);
    expect(readScale({ getItem: () => null })).toBe(1);
  });
});
