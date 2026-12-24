// @vitest-environment happy-dom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it } from "vitest";
import { GetStartedView, type Progress } from "../GetStarted";

const steps = [
  { id: "customers", label: "Add your customers", why: "Bring in contacts.", href: "/import", done: true },
  { id: "email", label: "Connect your email", why: "See emails.", href: "/mail", done: false },
  { id: "form", label: "Put a form on your website", why: "Leads.", href: "/marketing", done: false },
];

async function show(progress: Progress): Promise<HTMLElement> {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  const host = document.createElement("div");
  document.body.appendChild(host);
  await act(async () => createRoot(host).render(<GetStartedView progress={progress} />));
  return host;
}

describe("GetStartedView", () => {
  it("shows the first open step as the one next action", async () => {
    const host = await show({ steps, done: 1, total: 3, next: "email" });
    expect(host.textContent).toContain("1 of 3 done");
    const next = [...host.querySelectorAll("a")].find((link) => link.textContent === "Do this next");
    expect(next?.getAttribute("href")).toBe("/mail");
    expect(host.querySelector('[role="progressbar"]')?.getAttribute("aria-valuenow")).toBe("33");
  });

  it("disappears when everything is done", async () => {
    const host = await show({ steps: steps.map((step) => ({ ...step, done: true })), done: 3, total: 3, next: "" });
    expect(host.textContent).toBe("");
  });
});
