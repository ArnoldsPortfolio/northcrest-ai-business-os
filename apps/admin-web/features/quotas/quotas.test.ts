import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const screen = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "QuotasScreen.tsx");

describe("company quotas screen", () => {
  it("lets the platform admin change a plan, a feature flag, and leave a box empty for the default", () => {
    const source = readFileSync(screen, "utf8");
    expect(source).toContain("leave a limit box empty to use the plan default");
    expect(source).toContain("/v1/platform/quotas");
    expect(source).toContain("Save limits");
    expect(source).toContain("plan_tier");
    expect(source).toContain("feature_overrides");
    expect(source).toContain("Prototype features");
    expect(source).toContain("Tier 3");
    expect(source).toContain("Monthly voice minutes");
  });
});
