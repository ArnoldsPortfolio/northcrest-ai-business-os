import { describe, expect, it } from "vitest";
import { blankFeedback, canSeeCompanyFeedback, categoryLabel, feedbackProblem, friendlyFeedbackError } from "../view";

const ok = { ...blankFeedback, message: "The invoice pay link is clear." };

describe("feedback form", () => {
  it("needs a note of a sensible length and accepts a blank score", () => {
    expect(feedbackProblem(ok)).toBe("");
    expect(feedbackProblem({ ...ok, message: " hi " })).toMatch(/little more/i);
    expect(feedbackProblem({ ...ok, message: "x".repeat(2001) })).toMatch(/too long/i);
    expect(feedbackProblem({ ...ok, rating: 6 })).toMatch(/1 to 5/);
  });

  it("shows the server's plain message, or a safe one", () => {
    expect(friendlyFeedbackError('{"detail":"Write a little more so we know what you mean."}')).toMatch(/little more/i);
    expect(friendlyFeedbackError('{"detail":"Too many attempts. Try again later."}')).toMatch(/too many/i);
    expect(friendlyFeedbackError("<html>500</html>")).toMatch(/try again/i);
  });

  it("lets the owner see company notes and keeps a dispatcher on their own", () => {
    expect(canSeeCompanyFeedback("owner")).toBe(true);
    expect(canSeeCompanyFeedback("dispatcher")).toBe(false);
    expect(categoryLabel("bug_report")).toBe("Bug Report");
  });
});
