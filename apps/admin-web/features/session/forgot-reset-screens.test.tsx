// @vitest-environment happy-dom
import { ForgotPasswordScreen } from "@/features/session/components/ForgotPasswordScreen";
import { ResetPasswordScreen } from "@/features/session/components/ResetPasswordScreen";
import { SignInScreen } from "@/features/session/components/SignInScreen";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

const noop = () => undefined;

describe("forgot and reset password screens", () => {
  it("puts a forgot-password link on sign in and keeps get-started", () => {
    const html = renderToStaticMarkup(
      createElement(SignInScreen, {
        fields: { email: "", password: "" },
        error: "",
        pending: false,
        onChange: noop,
        onSubmit: noop,
      }),
    );
    expect(html).toContain("Forgot password?");
    expect(html).toContain("/forgot-password");
    expect(html).toContain("/signup");
    expect(html).toContain("New company? Create account");
    expect(html).toContain("/get-started");
    expect(html).toContain("Prefer we set it up? Get started");
  });

  it("asks for an email and then shows the generic confirmation", () => {
    const form = renderToStaticMarkup(
      createElement(ForgotPasswordScreen, {
        email: "",
        error: "",
        pending: false,
        done: false,
        onEmail: noop,
        onSubmit: noop,
      }),
    );
    expect(form).toContain("Forgot password");
    expect(form).toContain("Send reset link");
    const done = renderToStaticMarkup(
      createElement(ForgotPasswordScreen, {
        email: "owner@example.test",
        error: "",
        pending: false,
        done: true,
        onEmail: noop,
        onSubmit: noop,
      }),
    );
    expect(done).toContain("If that email is on file, we sent a reset link.");
    expect(done).not.toContain("owner@example.test");
  });

  it("asks for a new password and reports a bad link", () => {
    const form = renderToStaticMarkup(
      createElement(ResetPasswordScreen, {
        password: "",
        again: "",
        error: "",
        pending: false,
        done: false,
        missingToken: false,
        onPassword: noop,
        onAgain: noop,
        onSubmit: noop,
      }),
    );
    expect(form).toContain("Choose a new password");
    expect(form).toContain("Save password");
    const missing = renderToStaticMarkup(
      createElement(ResetPasswordScreen, {
        password: "",
        again: "",
        error: "",
        pending: false,
        done: false,
        missingToken: true,
        onPassword: noop,
        onAgain: noop,
        onSubmit: noop,
      }),
    );
    expect(missing).toContain("This reset link is missing or incomplete.");
    const expired = renderToStaticMarkup(
      createElement(ResetPasswordScreen, {
        password: "",
        again: "",
        error: "This reset link has expired. Ask for a new one.",
        pending: false,
        done: false,
        missingToken: false,
        onPassword: noop,
        onAgain: noop,
        onSubmit: noop,
      }),
    );
    expect(expired).toContain("This reset link has expired.");
    const success = renderToStaticMarkup(
      createElement(ResetPasswordScreen, {
        password: "",
        again: "",
        error: "",
        pending: false,
        done: true,
        missingToken: false,
        onPassword: noop,
        onAgain: noop,
        onSubmit: noop,
      }),
    );
    expect(success).toContain("Password updated. Sign in with the new password.");
    expect(success).toContain("/login");
  });
});
