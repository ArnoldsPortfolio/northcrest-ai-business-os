import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { REFRESH_MS, observabilityPath, shouldAutoRefresh } from "./refresh";

const root = path.dirname(fileURLToPath(import.meta.url));
const screen = path.resolve(root, "ObservabilityScreen.tsx");
const refresh = path.resolve(root, "refresh.ts");

describe("observability screen", () => {
  it("loads the admin endpoint, refreshes every 30 seconds, and pauses while the tab is hidden", () => {
    const source = readFileSync(screen, "utf8");
    const helper = readFileSync(refresh, "utf8");
    expect(helper).toContain("/v1/admin/observability");
    expect(source).toContain("Refresh now");
    expect(source).toContain("visibilitychange");
    expect(REFRESH_MS).toBe(30_000);
    expect(shouldAutoRefresh("hidden")).toBe(false);
    expect(shouldAutoRefresh("visible")).toBe(true);
    expect(observabilityPath("error", "api")).toBe("/v1/admin/observability?level=error&category=api");
  });
});
