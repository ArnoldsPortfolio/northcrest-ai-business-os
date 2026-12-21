import { describe, expect, it } from "vitest";
import { blankSignupFields, signupError, signupProblem } from "./signup-form";

const ready = {
  full_name: "Casey Rivera",
  company_name: "Pinecrest Heating",
  email: "casey.rivera@pinecrest.example.test",
  password: "pinecrest-owner-1",
};

describe("signup form checks", () => {
  it("starts empty and accepts a complete form", () => {
    expect(blankSignupFields).toEqual({ full_name: "", company_name: "", email: "", password: "" });
    expect(signupProblem(ready)).toBe("");
  });

  it("asks for each missing field and a strong password", () => {
    expect(signupProblem({ ...ready, company_name: " " })).toBe("Add your company name.");
    expect(signupProblem({ ...ready, full_name: "" })).toBe("Add your name.");
    expect(signupProblem({ ...ready, email: "nope" })).toBe("Add an email address we can reach you at.");
    expect(signupProblem({ ...ready, password: "short" })).toBe("Use at least 10 characters.");
    expect(signupProblem({ ...ready, password: "has spaces here" })).toBe("Passwords cannot include spaces.");
  });

  it("shows the server sentence and hides raw failures", () => {
    expect(signupError(new Error('{"detail":"That email already has an account. Sign in or use another email."}'))).toBe(
      "That email already has an account. Sign in or use another email.",
    );
    expect(signupError(new Error("429 Too many attempts"))).toBe("Too many attempts. Wait a bit and try again.");
    expect(signupError(new Error("traceback"))).toBe("Could not create the account. Try again in a moment.");
  });
});
