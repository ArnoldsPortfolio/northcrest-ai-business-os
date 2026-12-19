// @vitest-environment happy-dom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Analytics } from "../mail";

const calls: string[] = [];
let report: Analytics;

vi.mock("@/lib/api", () => ({
  api: async (path: string) => {
    calls.push(path);
    if (path.startsWith("/v1/mail/analytics/conversations")) {
      return {
        threads: [
          {
            id: "t1",
            subject: "Slow one",
            contact_name: "Marcus",
            contact_email: "m@x.test",
            priority: "high",
            owner_name: null,
            response_minutes: 90,
          },
        ],
      };
    }
    if (path.startsWith("/v1/mail/analytics")) return report;
    throw new Error("unexpected call");
  },
}));

async function show(onOpen = vi.fn()) {
  const { AnalyticsScreen } = await import("../AnalyticsScreen");
  const host = document.createElement("div");
  document.body.appendChild(host);
  await act(async () => {
    createRoot(host).render(<AnalyticsScreen onOpen={onOpen} />);
  });
  await act(async () => {});
  return { host, onOpen };
}

const button = (host: HTMLElement, text: string) => [...host.querySelectorAll("button")].find((item) => item.textContent?.includes(text));

beforeEach(() => {
  document.body.innerHTML = "";
  calls.length = 0;
  report = {
    range: { since: "2026-11-20", until: "2026-12-19", days: 30 },
    first_response: { answered: 3, average_minutes: 60, median_minutes: 45, definition: "Time from first message to our first reply." },
    unanswered: { count: 2, definition: "Waiting on us." },
    overdue: { count: 0, definition: "Past the follow-up date." },
    open_by_owner: {
      rows: [
        { owner_id: null, owner_name: "Unassigned", count: 2 },
        { owner_id: "u1", owner_name: "Jordan Hale", count: 1 },
      ],
      total: 3,
      definition: "Grouped by owner.",
    },
    volume: {
      total: 4,
      by_day: [
        { day: "2026-12-18", count: 1 },
        { day: "2026-12-19", count: 3 },
      ],
      definition: "New conversations per day.",
    },
  };
});

describe("email analytics", () => {
  it("shows every metric with its definition, and a dash instead of zero when nothing was answered", async () => {
    report.first_response = { answered: 0, average_minutes: null, median_minutes: null, definition: "Nothing here." };
    const { host } = await show();
    const text = host.textContent ?? "";
    for (const title of [
      "First response time",
      "Unanswered conversations",
      "Overdue follow-ups",
      "Open conversations by owner",
      "Incoming conversations over time",
    ]) {
      expect(text).toContain(title);
    }
    expect(text).toContain("What this counts: Nothing here.");
    expect(text).toContain("What this counts: Waiting on us.");
    expect(text).toContain("— average");
    expect(calls[0]).toMatch(/^\/v1\/mail\/analytics\?since=\d{4}-\d{2}-\d{2}&until=\d{4}-\d{2}-\d{2}$/);
  });

  it("shows average and median, and a button that opens the slowest first", async () => {
    const { host } = await show();
    expect(host.textContent).toContain("1 hr average");
    expect(host.textContent).toContain("45 min median");
    await act(async () => button(host.querySelector('[aria-label="First response time"]') as HTMLElement, "See conversations")?.click());
    expect(calls.at(-1)).toContain("metric=first_response");
    expect(host.textContent).toContain("Replied in 1 hr 30 min");
  });

  it("opens the conversations for one owner, and opens a conversation from the list", async () => {
    const { host, onOpen } = await show();
    await act(async () => button(host, "Jordan Hale")?.click());
    expect(calls.at(-1)).toContain("metric=open");
    expect(calls.at(-1)).toContain("owner=u1");
    await act(async () => button(host, "Slow one")?.click());
    expect(onOpen).toHaveBeenCalledWith("t1");
  });

  it("opens one day from the chart, and disables see-conversations when there is nothing behind a number", async () => {
    const { host } = await show();
    await act(async () => (host.querySelector('button[aria-label="2026-12-19: 3 new"]') as HTMLButtonElement).click());
    expect(calls.at(-1)).toContain("day=2026-12-19");
    const overdue = button(
      host.querySelector('[aria-label="Overdue follow-ups"]') as HTMLElement,
      "See conversations",
    ) as HTMLButtonElement;
    expect(overdue.disabled).toBe(true);
  });

  it("asks again with new dates when the range changes", async () => {
    const { host } = await show();
    const range = host.querySelector('select[aria-label="Range"]') as HTMLSelectElement;
    await act(async () => {
      range.value = "7";
      range.dispatchEvent(new Event("change", { bubbles: true }));
    });
    const last = calls.filter((path) => path.startsWith("/v1/mail/analytics?")).at(-1) as string;
    const [, since, until] = last.match(/since=([\d-]+)&until=([\d-]+)/) as RegExpMatchArray;
    expect((new Date(until).getTime() - new Date(since).getTime()) / 86400000).toBe(6);
  });
});
