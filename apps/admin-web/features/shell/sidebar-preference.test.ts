import { describe, expect, it } from "vitest";
import { readCollapsed, writeCollapsed } from "./sidebar-preference";

describe("sidebar preference", () => {
  it("starts collapsed and remembers an open rail", () => {
    const values = new Map<string, string>();
    const storage = {
      getItem: (key: string) => values.get(key) ?? null,
      setItem: (key: string, value: string) => values.set(key, value),
    };
    expect(readCollapsed(storage)).toBe(true);
    writeCollapsed(storage, false);
    expect(readCollapsed(storage)).toBe(false);
    writeCollapsed(storage, true);
    expect(readCollapsed(storage)).toBe(true);
  });
});

describe("agents list preference", () => {
  it("is open by default and remembers a close", async () => {
    const { readAgentsOpen, writeAgentsOpen } = await import("./sidebar-preference");
    const store = new Map<string, string>();
    const storage = {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => void store.set(key, value),
    };
    expect(readAgentsOpen(storage)).toBe(true);
    writeAgentsOpen(storage, false);
    expect(readAgentsOpen(storage)).toBe(false);
    writeAgentsOpen(storage, true);
    expect(readAgentsOpen(storage)).toBe(true);
  });
});
