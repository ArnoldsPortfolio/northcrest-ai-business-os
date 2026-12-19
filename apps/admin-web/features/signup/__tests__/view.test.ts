import { describe, expect, it } from "vitest";
import { applicationProblem, blankApplication, friendlyApplyError, hasWant, toggleWant } from "../view";

const ok = { ...blankApplication, company_name: "Test Roofing", contact_name: "Sam", email: "sam@example.test" };

describe("get started form", () => {
  it("needs a company, a name and a working email", () => {
    expect(applicationProblem(ok)).toBe("");
    expect(applicationProblem({ ...ok, company_name: " " })).toMatch(/company/i);
    expect(applicationProblem({ ...ok, contact_name: "" })).toMatch(/name/i);
    expect(applicationProblem({ ...ok, email: "sam@" })).toMatch(/email/i);
  });

  it("picks and unpicks wants as lines of one text field", () => {
    const one = toggleWant("", "Email marketing");
    const two = toggleWant(one, "Send quotes and invoices");
    expect(two).toBe("Email marketing\nSend quotes and invoices");
    expect(hasWant(two, "Email marketing")).toBe(true);
    expect(toggleWant(two, "Email marketing")).toBe("Send quotes and invoices");
  });

  it("shows the server's plain message, or a safe one", () => {
    expect(friendlyApplyError('{"detail":"Add your name."}')).toBe("Add your name.");
    expect(friendlyApplyError("<html>500</html>")).toMatch(/try again/i);
  });
});
