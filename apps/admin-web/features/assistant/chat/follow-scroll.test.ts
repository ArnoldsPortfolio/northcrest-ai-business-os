import { describe, expect, it } from "vitest";
import { distanceFromBottom } from "./follow-scroll";

describe("follow scroll", () => {
  it("measures how far the reader is from the newest text", () => {
    expect(distanceFromBottom({ scrollHeight: 2000 }, 1100, 900)).toBe(0);
    expect(distanceFromBottom({ scrollHeight: 2000 }, 500, 900)).toBe(600);
  });
});
