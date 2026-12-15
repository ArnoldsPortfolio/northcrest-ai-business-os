import { describe, expect, it } from "vitest";
import { readCollapsed, writeCollapsed } from "./sidebar-preference";

describe("sidebar preference", () => {
  it("remembers a collapsed rail", () => {
    const values = new Map<string, string>();
    const storage = {
      getItem: (key: string) => values.get(key) ?? null,
      setItem: (key: string, value: string) => values.set(key, value),
    };
    expect(readCollapsed(storage)).toBe(false);
    writeCollapsed(storage, true);
    expect(readCollapsed(storage)).toBe(true);
    writeCollapsed(storage, false);
    expect(readCollapsed(storage)).toBe(false);
  });
});
