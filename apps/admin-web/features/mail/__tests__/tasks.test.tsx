// @vitest-environment happy-dom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it, vi } from "vitest";
import { TaskPanel } from "../TaskPanel";
import type { Task } from "../mail";

const suggested: Task = {
  id: "k1",
  title: "Send a corrected invoice",
  due_at: "2026-12-25T17:00:00Z",
  status: "suggested",
  source_text: "Please send a corrected invoice before Friday.",
  owner_id: null,
  owner_name: null,
  completed_at: null,
};

function show(tasks: Task[], handlers: Partial<Parameters<typeof TaskPanel>[0]> = {}) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const props = {
    tasks,
    members: [{ id: "u1", full_name: "Jordan Hale", role: "owner" }],
    busy: false,
    onConfirm: vi.fn(),
    onDismiss: vi.fn(),
    onComplete: vi.fn(),
    onAdd: vi.fn(),
    ...handlers,
  };
  act(() => createRoot(host).render(<TaskPanel {...props} />));
  return { host, props };
}

const button = (host: HTMLElement, text: string) => [...host.querySelectorAll("button")].find((item) => item.textContent?.includes(text));

describe("suggested tasks", () => {
  it("shows the sentence a suggestion came from and does nothing until confirmed", () => {
    const { host, props } = show([suggested]);
    expect(host.textContent).toContain("Suggested task");
    expect(host.textContent).toContain("Please send a corrected invoice before Friday.");
    expect(props.onConfirm).not.toHaveBeenCalled();
  });

  it("confirms with the title and owner the person chose", () => {
    const { host, props } = show([suggested]);
    const title = host.querySelector('input[aria-label="Task title"]') as HTMLInputElement;
    const owner = host.querySelector('select[aria-label="Task owner"]') as HTMLSelectElement;
    act(() => {
      const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set;
      set?.call(title, "Send Marcus the invoice");
      title.dispatchEvent(new Event("input", { bubbles: true }));
      owner.value = "u1";
      owner.dispatchEvent(new Event("change", { bubbles: true }));
    });
    act(() => button(host, "Confirm task")?.click());
    expect(props.onConfirm).toHaveBeenCalledWith("k1", { title: "Send Marcus the invoice", due_at: expect.any(String), owner_id: "u1" });
  });

  it("can dismiss a suggestion, and complete a confirmed task from its checkbox", () => {
    const open: Task = { ...suggested, id: "k2", status: "open", title: "Call the supplier" };
    const { host, props } = show([suggested, open]);
    act(() => button(host, "Dismiss")?.click());
    expect(props.onDismiss).toHaveBeenCalledWith("k1");
    act(() => (host.querySelector('input[type="checkbox"]') as HTMLInputElement).click());
    expect(props.onComplete).toHaveBeenCalledWith("k2");
  });

  it("says when there are no tasks", () => {
    const { host } = show([]);
    expect(host.textContent).toContain("No tasks found");
  });
});
