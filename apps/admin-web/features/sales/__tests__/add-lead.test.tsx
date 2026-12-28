// @vitest-environment happy-dom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AddLeadForm } from "../components/AddLeadForm";

const api = vi.fn();
vi.mock("@/lib/api", () => ({ api: (...args: unknown[]) => api(...args) }));

function type(input: HTMLInputElement, value: string) {
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set?.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
}
const field = (host: HTMLElement, label: string) =>
  [...host.querySelectorAll("label")]
    .find((item) => item.textContent?.startsWith(label))
    ?.querySelector("input,select") as HTMLInputElement;
const button = (host: HTMLElement, text: string) => [...host.querySelectorAll("button")].find((item) => item.textContent?.includes(text));

async function show(onDone = vi.fn()) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  await act(async () => createRoot(host).render(<AddLeadForm onDone={onDone} onCancel={vi.fn()} />));
  return { host, onDone };
}

describe("Add a lead", () => {
  beforeEach(() => {
    document.body.innerHTML = "";
    api.mockReset();
    api.mockImplementation(async (path: string) =>
      path === "/v1/leads/options" ? { technicians: [{ id: "t1", name: "Riley Brooks" }] } : { message: "Lead added" },
    );
  });

  it("needs a name and a phone or email before it can save", async () => {
    const { host } = await show();
    expect(button(host, "Save lead")?.hasAttribute("disabled")).toBe(true);
    await act(async () => type(field(host, "Name"), "Ana Cole"));
    expect(button(host, "Save lead")?.hasAttribute("disabled")).toBe(true);
    await act(async () => type(field(host, "Phone"), "303 555 0192"));
    expect(button(host, "Save lead")?.hasAttribute("disabled")).toBe(false);
  });

  it("sends the text consent and the visit, and says a text will follow", async () => {
    const { host, onDone } = await show();
    await act(async () => type(field(host, "Name"), "Ana Cole"));
    await act(async () => type(field(host, "Phone"), "303 555 0192"));
    await act(async () => (host.querySelector("input[type=checkbox]") as HTMLInputElement).click());
    await act(async () => ([...host.querySelectorAll("input[type=checkbox]")][1] as HTMLInputElement).click());
    await act(async () => type(field(host, "Day and time"), "2026-12-29T10:00"));
    await act(async () => {
      const select = field(host, "Who is going") as unknown as HTMLSelectElement;
      select.value = "t1";
      select.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await act(async () => button(host, "Save lead")?.click());
    const call = api.mock.calls.find((item) => item[0] === "/v1/leads");
    expect(JSON.parse((call?.[1] as RequestInit).body as string)).toMatchObject({
      name: "Ana Cole",
      sms_consent: true,
      visit_at: "2026-12-29T10:00",
      technician_id: "t1",
    });
    expect(onDone).toHaveBeenCalledWith(expect.stringContaining("A text goes to Ana"));
  });

  it("shows the server's plain reason when the visit cannot be booked", async () => {
    api.mockImplementation(async (path: string) => {
      if (path === "/v1/leads")
        throw new Error(JSON.stringify({ detail: "That technician is already booked then. Pick another time or another person." }));
      return { technicians: [] };
    });
    const { host } = await show();
    await act(async () => type(field(host, "Name"), "Ana Cole"));
    await act(async () => type(field(host, "Phone"), "303 555 0192"));
    await act(async () => button(host, "Save lead")?.click());
    expect(host.querySelector("[role=alert]")?.textContent).toContain("already booked");
  });
});
