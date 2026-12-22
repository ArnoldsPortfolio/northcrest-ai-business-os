import { describe, expect, it } from "vitest";
import { salesHref, salesView } from "../view";

describe("sales view", () => {
  it("opens on leads and companies together, and keeps the pipeline and calendar tabs", () => {
    expect(salesView(null)).toBe("leads");
    expect(salesView("nonsense")).toBe("leads");
    expect(salesView("companies")).toBe("leads");
    expect(salesView("leads")).toBe("leads");
    expect(salesView("pipeline")).toBe("pipeline");
    expect(salesView("calendar")).toBe("calendar");
  });

  it("links each tab", () => {
    expect(salesHref("leads")).toBe("/sales");
    expect(salesHref("pipeline")).toBe("/sales?view=pipeline");
    expect(salesHref("calendar")).toBe("/sales?view=calendar");
  });
});
