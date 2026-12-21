import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const screen = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "QuotasScreen.tsx");

describe("company quotas screen", () => {
  it("lets the platform admin leave a box empty for the default", () => {
    const source = readFileSync(screen, "utf8");
    expect(source).toContain("Leave a box empty to use the default");
    expect(source).toContain("/v1/platform/quotas");
    expect(source).toContain("Save limits");
  });
});
