import { describe, expect, it } from "vitest";
import { salesHref, salesView } from "../view";

describe("sales view", () => {
  it("opens on companies and keeps the other tabs", () => {
    expect(salesView(null)).toBe("companies");
    expect(salesView("nonsense")).toBe("companies");
    expect(salesView("leads")).toBe("leads");
    expect(salesView("pipeline")).toBe("pipeline");
  });

  it("links each tab", () => {
    expect(salesHref("companies")).toBe("/sales");
    expect(salesHref("leads")).toBe("/sales?view=leads");
    expect(salesHref("pipeline")).toBe("/sales?view=pipeline");
  });
});
