import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const admin = path.resolve(root, "../..");

const JARGON = /\b(tenant|webhook|node|catalog|endpoint|langgraph|uuid)\b|\bF\d{1,2}\b|\bRLS\b|localhost|https?:\/\//i;

function readAll(dir: string): string {
  return readdirSync(dir)
    .filter((name) => name.endsWith(".tsx"))
    .map((name) => readFileSync(path.join(dir, name), "utf8"))
    .join("\n");
}

describe("owner-facing copy", () => {
  it("keeps jargon out of setup and sign-in", () => {
    const source = [
      readAll(path.join(root, "components")),
      readFileSync(path.join(root, "sample.ts"), "utf8"),
      readFileSync(path.join(admin, "features/session/components/SignInScreen.tsx"), "utf8"),
      readFileSync(path.join(admin, "features/session/components/SignUpScreen.tsx"), "utf8"),
      readFileSync(path.join(admin, "app/login/page.tsx"), "utf8"),
      readFileSync(path.join(admin, "app/signup/page.tsx"), "utf8"),
      readFileSync(path.join(admin, "app/(desk)/onboarding/page.tsx"), "utf8"),
    ].join("\n");
    expect(source).not.toMatch(JARGON);
  });
});
