import { describe, expect, it } from "vitest";
import { salesHref, salesView } from "../view";

describe("sales view", () => {
  it("opens the job board only when the query asks for pipeline", () => {
    expect(salesView(null)).toBe("leads");
    expect(salesView("leads")).toBe("leads");
    expect(salesView("pipeline")).toBe("pipeline");
    expect(salesHref("pipeline")).toBe("/sales?view=pipeline");
    expect(salesHref("leads")).toBe("/sales");
  });
});
