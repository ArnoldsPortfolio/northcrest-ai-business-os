import { describe, expect, it } from "vitest";
import { fitHeight, shouldSubmit } from "./composer-keys";

describe("composer keys", () => {
  it("sends on Enter and not on Shift+Enter", () => {
    expect(shouldSubmit({ key: "Enter", shiftKey: false })).toBe(true);
    expect(shouldSubmit({ key: "Enter", shiftKey: true })).toBe(false);
    expect(shouldSubmit({ key: "a", shiftKey: false })).toBe(false);
  });
  it("does not send while an input method is composing", () => {
    expect(shouldSubmit({ key: "Enter", shiftKey: false, isComposing: true })).toBe(false);
    expect(shouldSubmit({ key: "Enter", shiftKey: false, nativeEvent: { isComposing: true } })).toBe(false);
  });
  it("caps the box height", () => {
    expect(fitHeight(40)).toBe(40);
    expect(fitHeight(900)).toBe(168);
  });
});
