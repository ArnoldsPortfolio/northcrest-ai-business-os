import SignupPage from "@/app/signup/page";
import { SignInScreen } from "@/features/session/components/SignInScreen";
import { SignUpScreen } from "@/features/session/components/SignUpScreen";
import { blankSignupFields } from "@/features/session/signup-form";
// @vitest-environment happy-dom
import { GetStartedScreen } from "@/features/signup/GetStartedScreen";
import { act } from "react";
import { createElement } from "react";
import { createRoot } from "react-dom/client";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

const noop = () => undefined;
const api = vi.fn();
const push = vi.fn();

vi.mock("@/lib/api", () => ({ api: (...args: unknown[]) => api(...args) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

describe("create account screens", () => {
  it("puts create account on sign in and keeps get-started, forgot-password, and sign in", () => {
    const html = renderToStaticMarkup(
      createElement(SignInScreen, {
        fields: { email: "", password: "" },
        error: "",
        pending: false,
        onChange: noop,
        onSubmit: noop,
      }),
    );
    expect(html).toContain("/signup");
    expect(html).toContain("Create account");
    expect(html).toContain("/get-started");
    expect(html).toContain("/forgot-password");
    expect(html).toContain("/pricing");
  });

  it("asks for name, company, email, and password", () => {
    const html = renderToStaticMarkup(
      createElement(SignUpScreen, {
        fields: blankSignupFields,
        error: "",
        pending: false,
        onChange: noop,
        onSubmit: noop,
      }),
    );
    expect(html).toContain("Create account");
    expect(html).toContain("Your name");
    expect(html).toContain("Company name");
    expect(html).toContain("Email");
    expect(html).toContain("Password");
    expect(html).toContain("/login");
    expect(html).toContain("/forgot-password");
    expect(html).toContain("/pricing");
  });

  it("offers create account and sign in on get-started", () => {
    const html = renderToStaticMarkup(createElement(GetStartedScreen));
    expect(html).toContain("/signup");
    expect(html).toContain("Create account");
    expect(html).toContain("/login");
    expect(html).toContain("/pricing");
  });
});

describe("create account submission", () => {
  beforeEach(() => {
    document.body.innerHTML = "";
    api.mockReset();
    push.mockReset();
  });

  async function show() {
    const host = document.createElement("div");
    document.body.appendChild(host);
    await act(async () => createRoot(host).render(createElement(SignupPage)));
    return host;
  }

  async function fill(host: HTMLElement, values: Record<string, string>) {
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set;
    for (const [label, value] of Object.entries(values)) {
      const field = [...host.querySelectorAll("label")].find((item) => item.textContent?.startsWith(label));
      const input = field?.querySelector("input");
      if (!input) throw new Error(`missing ${label}`);
      await act(async () => {
        setter?.call(input, value);
        input.dispatchEvent(new Event("input", { bubbles: true }));
      });
    }
  }

  it("shows a validation sentence and does not submit a weak password", async () => {
    const host = await show();
    await fill(host, {
      "Your name": "Casey Rivera",
      "Company name": "Pinecrest Heating",
      Email: "casey.rivera@pinecrest.example.test",
      Password: "short",
    });
    await act(async () => host.querySelector("form")?.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })));
    expect(host.textContent).toContain("Use at least 10 characters.");
    expect(api).not.toHaveBeenCalled();
  });

  it("submits a complete form and opens the workspace", async () => {
    api.mockResolvedValue({ full_name: "Casey Rivera", role: "owner" });
    const host = await show();
    await fill(host, {
      "Your name": "Casey Rivera",
      "Company name": "Pinecrest Heating",
      Email: "casey.rivera@pinecrest.example.test",
      Password: "pinecrest-owner-1",
    });
    await act(async () => host.querySelector("form")?.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })));
    expect(api).toHaveBeenCalledWith("/v1/auth/signup", {
      method: "POST",
      body: JSON.stringify({
        full_name: "Casey Rivera",
        company_name: "Pinecrest Heating",
        email: "casey.rivera@pinecrest.example.test",
        password: "pinecrest-owner-1",
      }),
    });
    expect(push).toHaveBeenCalledWith("/");
  });
});
