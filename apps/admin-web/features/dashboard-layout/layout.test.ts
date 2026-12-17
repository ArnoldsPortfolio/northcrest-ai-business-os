import { describe, expect, it } from "vitest";
import { DEFAULT_LAYOUT, moveSlot, normalizeLayout, patchSlot } from "./layout";

describe("dashboard layout", () => {
  it("falls back to the default for junk", () => {
    expect(normalizeLayout(null)).toEqual(DEFAULT_LAYOUT);
    expect(normalizeLayout("x")).toEqual(DEFAULT_LAYOUT);
  });
  it("drops unknown and duplicate widgets and appends new ones", () => {
    const out = normalizeLayout([{ id: "agents", span: 1, hidden: true }, { id: "agents", span: 2 }, { id: "bogus" }]);
    expect(out.map((slot) => slot.id)).toEqual(["agents", "kpis", "volume", "fleet"]);
    expect(out[0]).toEqual({ id: "agents", span: 1, hidden: true });
  });
  it("moves and patches without mutating", () => {
    const moved = moveSlot(DEFAULT_LAYOUT, 0, 2);
    expect(moved.map((slot) => slot.id)).toEqual(["volume", "agents", "kpis", "fleet"]);
    expect(DEFAULT_LAYOUT[0].id).toBe("kpis");
    expect(moveSlot(DEFAULT_LAYOUT, 0, 9)).toBe(DEFAULT_LAYOUT);
    expect(patchSlot(DEFAULT_LAYOUT, "fleet", { span: 1 })[3].span).toBe(1);
  });
});
