import { describe, expect, it } from "vitest";
import { FORGOT_CONFIRMATION, resetPasswordProblem, resetProblemText } from "./reset-password";

describe("reset password checks", () => {
  it("asks for a long password with no spaces that matches", () => {
    expect(resetPasswordProblem("short", "short")).toBe("Use at least 10 characters.");
    expect(resetPasswordProblem("has spaces here", "has spaces here")).toBe("Passwords cannot include spaces.");
    expect(resetPasswordProblem("long-enough-1", "long-enough-2")).toBe("The two new passwords are not the same.");
    expect(resetPasswordProblem("long-enough-1", "long-enough-1")).toBe("");
  });

  it("shows the server sentence and hides raw failures", () => {
    expect(resetProblemText('{"detail":"This reset link has expired. Ask for a new one."}')).toBe(
      "This reset link has expired. Ask for a new one.",
    );
    expect(resetProblemText("nope")).toBe("Could not reset the password.");
    expect(FORGOT_CONFIRMATION).toContain("If that email is on file");
  });
});
