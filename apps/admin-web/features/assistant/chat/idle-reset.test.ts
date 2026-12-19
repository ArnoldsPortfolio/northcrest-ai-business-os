import { describe, expect, it } from "vitest";
import { IDLE_RESET_MS, canIdleReset } from "./idle-reset";

const quiet = { hasMessages: true, sending: false, waitingApproval: false, draft: "", listening: false, queued: 0 };

describe("idle reset", () => {
  it("waits ten minutes", () => {
    expect(IDLE_RESET_MS).toBe(600_000);
  });
  it("resets a finished, quiet chat", () => {
    expect(canIdleReset(quiet)).toBe(true);
  });
  it("has nothing to reset on the opening screen", () => {
    expect(canIdleReset({ ...quiet, hasMessages: false })).toBe(false);
  });
  it.each([
    ["a reply in flight", { sending: true }],
    ["a card waiting for approval", { waitingApproval: true }],
    ["typed text", { draft: "hello" }],
    ["the mic open", { listening: true }],
    ["queued messages", { queued: 2 }],
  ])("never resets with %s", (_name, change) => {
    expect(canIdleReset({ ...quiet, ...change })).toBe(false);
  });
  it("treats a blank draft as empty", () => {
    expect(canIdleReset({ ...quiet, draft: "   " })).toBe(true);
  });
});
