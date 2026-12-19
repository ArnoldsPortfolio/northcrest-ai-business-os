// @vitest-environment happy-dom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Overview, Thread } from "../mail";

const replace = vi.fn();
let search = "";
const calls: string[] = [];
let overview: Overview;
let threads: Thread[];

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
  usePathname: () => "/mail",
  useSearchParams: () => new URLSearchParams(search),
}));
vi.mock("@/lib/api", () => ({
  api: async (path: string) => {
    calls.push(path);
    if (path.startsWith("/v1/mail/overview")) return overview;
    if (path.startsWith("/v1/mail/threads?")) return { threads };
    throw new Error("unexpected call");
  },
}));

const thread = (over: Partial<Thread>): Thread => ({
  id: "t1",
  subject: "Invoice 1042 disputed",
  summary: "Customer disputes a line.",
  contact_name: "Marcus Webb",
  contact_email: "marcus@example.test",
  category: "Billing",
  priority: "high",
  priority_reason: "Deadline Friday.",
  status: "open",
  needs_reply: true,
  owner_id: null,
  owner_name: null,
  follow_up_at: null,
  snoozed_until: null,
  last_message_at: new Date().toISOString(),
  account_id: "a1",
  account_label: "Billing",
  account_address: "billing@example.test",
  overdue: false,
  next_action: "Reply to Marcus Webb.",
  priority_manual: false,
  category_manual: false,
  contact_important: false,
  account_provider: "sample",
  ...over,
});

async function show() {
  const { MailScreen } = await import("../MailScreen");
  const host = document.createElement("div");
  document.body.appendChild(host);
  await act(async () => {
    createRoot(host).render(<MailScreen />);
  });
  await act(async () => {});
  return host;
}

beforeEach(() => {
  document.body.innerHTML = "";
  calls.length = 0;
  replace.mockReset();
  search = "";
  overview = {
    me: { id: "u1", full_name: "Jordan Hale" },
    counts: { attention: 2, needs_reply: 3, waiting: 1, overdue: 1, unassigned: 4, workload: 5, snoozed: 0 },
    summary: {
      since: "2026-12-19T09:00:00Z",
      sections: [
        { title: "Important new conversations", items: [{ kind: "fact", text: "Urgent: Leak", thread_id: "t1" }] },
        { title: "Suggested for today", items: [{ kind: "suggestion", text: "Assign an owner to: Quote", thread_id: "t2" }] },
      ],
    },
    accounts: [
      {
        id: "a1",
        label: "Billing",
        address: "billing@example.test",
        provider: "sample",
        last_synced_at: null,
        sync_error: "",
        failed: false,
      },
      {
        id: "a2",
        label: "Sales line",
        address: "sales@example.test",
        provider: "sample",
        last_synced_at: null,
        sync_error: "Sign-in expired.",
        failed: true,
      },
    ],
    members: [{ id: "u1", full_name: "Jordan Hale", role: "owner" }],
    categories: ["Billing"],
  };
  threads = [thread({})];
});

describe("email dashboard", () => {
  it("shows the five cards with counts, a failed-sync warning, and conversations with their owner and next action", async () => {
    const host = await show();
    const text = host.textContent ?? "";
    for (const title of ["Needs attention", "Needs reply", "Waiting on others", "Overdue follow-ups", "Team workload"])
      expect(text).toContain(title);
    expect(text).toContain("4 unassigned · 1 overdue");
    expect(host.querySelector('[role="alert"]')?.textContent).toContain("Sales line");
    expect(text).toContain("Marcus Webb");
    expect(text).toContain("Unassigned");
    expect(text).toContain("Next: Reply to Marcus Webb.");
    expect(text).toContain("Deadline Friday.");
  });

  it("opens the matching list when a card is clicked", async () => {
    const host = await show();
    const card = [...host.querySelectorAll("button")].find((button) => button.textContent?.includes("Overdue follow-ups"));
    await act(async () => card?.click());
    expect(replace).toHaveBeenCalledWith("/mail?list=overdue");
  });

  it("keeps the filters in the address when a summary line opens a conversation", async () => {
    search = "list=needs_reply&q=invoice";
    const host = await show();
    expect(calls.some((path) => path.includes("list=needs_reply") && path.includes("q=invoice"))).toBe(true);
    const line = [...host.querySelectorAll("button")].find((button) => button.textContent?.includes("Assign an owner"));
    await act(async () => line?.click());
    expect(replace).toHaveBeenCalledWith("/mail?list=needs_reply&q=invoice&thread=t2");
  });

  it("labels summary lines as fact or suggested", async () => {
    const host = await show();
    const text = host.textContent ?? "";
    expect(text).toContain("Fact");
    expect(text).toContain("Suggested");
  });

  it("groups the daily summary into sections, says since when, and can refresh", async () => {
    const host = await show();
    const text = host.textContent ?? "";
    expect(text).toContain("Important new conversations");
    expect(text).toContain("Suggested for today");
    expect(text).toMatch(/Daily summary · since/);
    const before = calls.filter((path) => path.startsWith("/v1/mail/overview")).length;
    const refresh = [...host.querySelectorAll("button")].find((button) => button.textContent?.includes("Refresh"));
    await act(async () => refresh?.click());
    expect(calls.filter((path) => path.startsWith("/v1/mail/overview")).length).toBe(before + 1);
  });

  it("says nothing needs you when every section is empty", async () => {
    overview.summary.sections = [];
    const host = await show();
    expect(host.textContent).toContain("Nothing needs you");
  });

  it("offers sample mail when no account is connected", async () => {
    overview.accounts = [];
    const host = await show();
    expect(host.textContent).toContain("No mail accounts yet");
    expect(host.textContent).toContain("Add sample mail");
  });

  it("says so when the list is empty", async () => {
    threads = [];
    const host = await show();
    expect(host.textContent).toContain("Inbox clear");
  });
});
