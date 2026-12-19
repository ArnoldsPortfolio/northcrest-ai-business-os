import { describe, expect, it } from "vitest";
import { passwordProblem, problemText } from "../view";

describe("passwordProblem", () => {
  it("accepts a good change", () => {
    expect(passwordProblem("old-password-1", "new-password-22", "new-password-22")).toBe("");
  });
  it("catches each mistake with a plain sentence", () => {
    expect(passwordProblem("", "new-password-22", "new-password-22")).toMatch(/current/);
    expect(passwordProblem("old", "short", "short")).toMatch(/10 characters/);
    expect(passwordProblem("old", "has some spaces here", "has some spaces here")).toMatch(/spaces/);
    expect(passwordProblem("same-password-1", "same-password-1", "same-password-1")).toMatch(/different/);
    expect(passwordProblem("old", "new-password-22", "new-password-23")).toMatch(/not the same/);
  });
});

describe("problemText", () => {
  it("shows the server sentence and hides anything else", () => {
    expect(problemText('{"detail":"Your current password is not right."}')).toBe("Your current password is not right.");
    expect(problemText("<html>boom</html>")).toBe("Could not change the password.");
  });
});
