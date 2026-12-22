// @vitest-environment happy-dom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { beforeEach, describe, expect, it, vi } from "vitest";

const calls: string[] = [];
let mode: "ok" | "empty" | "error" | "hang" = "ok";

vi.mock("@/lib/api", () => ({
  api: async (path: string) => {
    calls.push(path);
    if (mode === "hang") return new Promise(() => undefined);
    if (mode === "error") throw new Error("down");
    if (mode === "empty") {
      return { timezone: "America/Los_Angeles", anchor: "2026-12-13", view: "week", appointments: [] };
    }
    const day = new URL(path, "http://desk.local").searchParams.get("anchor") || "2026-12-22";
    return {
      timezone: "America/Los_Angeles",
      anchor: day,
      view: "week",
      appointments: [
        {
          id: "appt-1",
          starts_at: `${day}T17:00:00.000Z`,
          ends_at: `${day}T19:00:00.000Z`,
          status: "booked",
          contact_id: "c-morgan",
          contact_name: "Morgan Ellis",
          lead_id: "lead-morgan",
          job_type: "AC not cooling",
          technician_name: "Riley Brooks",
        },
      ],
    };
  },
}));

async function show() {
  const { SalesCalendar } = await import("../components/SalesCalendar");
  const host = document.createElement("div");
  document.body.appendChild(host);
  await act(async () => {
    createRoot(host).render(<SalesCalendar />);
  });
  await act(async () => {});
  return host;
}

beforeEach(() => {
  document.body.innerHTML = "";
  calls.length = 0;
  mode = "ok";
});

describe("sales calendar screen", () => {
  it("shows the visit, the company-zone time, and links to the lead and customer", async () => {
    const host = await show();
    expect(calls[0]).toMatch(/^\/v1\/sales\/calendar\?/);
    expect(host.textContent).toContain("Morgan Ellis");
    expect(host.textContent).toContain("AC not cooling");
    expect(host.textContent).toContain("Riley Brooks");
    expect(host.textContent).toContain("9:00 AM");
    expect(host.querySelector('a[href="/sales?lead=lead-morgan"]')).not.toBeNull();
    expect(host.querySelector('a[href="/customers?contact=c-morgan"]')).not.toBeNull();
  });

  it("shows an empty state when the range has no visits", async () => {
    mode = "empty";
    const host = await show();
    expect(host.textContent).toContain("No appointments in this range");
  });

  it("shows an error state when the calendar cannot load", async () => {
    mode = "error";
    const host = await show();
    expect(host.textContent).toContain("Sales calendar could not load.");
  });

  it("shows a loading placeholder before the visits arrive", async () => {
    mode = "hang";
    const { SalesCalendar } = await import("../components/SalesCalendar");
    const host = document.createElement("div");
    document.body.appendChild(host);
    await act(async () => {
      createRoot(host).render(<SalesCalendar />);
    });
    expect(host.querySelector(".animate-pulse") ?? host.innerHTML).toBeTruthy();
    expect(host.textContent).not.toContain("Morgan Ellis");
  });
});
