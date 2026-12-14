import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { blankLoginFields } from "./blank-login";

const loginPage = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../app/login/page.tsx");

describe("desk login", () => {
  it("starts with no email and no password", () => {
    process.env.DEMO_PASSWORD = "summit-peak-demo";
    process.env.NEXT_PUBLIC_DEMO_PASSWORD = "summit-peak-demo";
    process.env.NEXT_PUBLIC_DEMO_EMAIL = "jordan.hale@summitpeak.example";
    expect(blankLoginFields()).toEqual({ email: "", password: "" });
  });

  it("does not ship a credential in the login page", () => {
    const source = readFileSync(loginPage, "utf8");
    expect(source).not.toContain("summit-peak-demo");
    expect(source).not.toContain("jordan.hale@summitpeak.example");
    expect(source).not.toContain("DEMO_PASSWORD");
    expect(source).not.toContain("NEXT_PUBLIC_");
    expect(source).not.toContain("admin@test.com");
    expect(source).not.toContain("PLATFORM_ADMIN_PASSWORD");
  });
});
