import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { signInError } from "./sign-in-message";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");

describe("sign-in errors", () => {
  it("says the email and password do not match", () => {
    const message = signInError(new Error('{"detail":"Unknown email or password"}'));
    expect(message).toBe("That email and password don't match. Check them and try again.");
    expect(message).not.toContain("{");
  });

  it("says to wait after too many attempts", () => {
    expect(signInError(new Error('{"detail":"Too many attempts. Try again later."}'))).toBe(
      "Too many sign-in attempts. Wait a bit and try again.",
    );
  });

  it("says the desk could not be reached", () => {
    expect(signInError(new TypeError("Failed to fetch"))).toContain("connection");
  });

  it("hides anything else", () => {
    expect(signInError(new Error("traceback at /v1/session/login"))).toBe("We couldn't sign you in. Try again in a moment.");
  });
});

describe("sign-in page", () => {
  it("keeps the same sign-in request and hides technical labels", () => {
    const page = readFileSync(path.join(root, "app/login/page.tsx"), "utf8");
    const screen = readFileSync(path.join(root, "features/session/components/SignInScreen.tsx"), "utf8");
    const source = `${page}\n${screen}`;
    expect(page).toContain('api("/v1/session/login"');
    expect(page).toContain('router.push("/")');
    for (const word of ["localhost", "http://", "https://", "DEMO_", "NEXT_PUBLIC_", "tenant", "webhook", "F1", "env"]) {
      expect(source.toLowerCase()).not.toContain(word.toLowerCase());
    }
  });
});
