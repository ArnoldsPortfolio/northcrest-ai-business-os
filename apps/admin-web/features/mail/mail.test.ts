import { describe, expect, it } from "vitest";
import { CARDS, NO_FILTERS, age, filtersFromParams, priorityTone, snoozeChoices, threadsPath, toParams } from "./mail";

describe("mail filters live in the address bar", () => {
  it("round-trips every filter, leaving defaults out", () => {
    const filters = {
      ...NO_FILTERS,
      list: "needs_reply" as const,
      q: "invoice",
      account: "a1",
      category: "Billing",
      owner: "unassigned",
      sort: "date" as const,
    };
    const params = toParams(filters, "t9");
    expect(params.get("thread")).toBe("t9");
    expect(filtersFromParams((key) => params.get(key))).toEqual(filters);
    expect(toParams(NO_FILTERS).toString()).toBe("");
  });
  it("falls back to the inbox for an unknown list", () => {
    expect(filtersFromParams((key) => (key === "list" ? "bogus" : null)).list).toBe("inbox");
  });
  it("always names the list in the request, so a card opens the matching list", () => {
    expect(threadsPath(NO_FILTERS)).toBe("/v1/mail/threads?list=inbox");
    expect(threadsPath({ ...NO_FILTERS, list: "overdue", q: "a b" })).toBe("/v1/mail/threads?list=overdue&q=a+b");
  });
});

describe("mail helpers", () => {
  it("has the five dashboard cards in order", () => {
    expect(CARDS.map((card) => card.list)).toEqual(["attention", "needs_reply", "waiting", "overdue", "workload"]);
  });
  it("shows how long a conversation has waited", () => {
    const now = new Date("2026-12-19T12:00:00Z");
    expect(age("2026-12-19T11:59:50Z", now)).toBe("just now");
    expect(age("2026-12-19T11:15:00Z", now)).toBe("45 min ago");
    expect(age("2026-12-19T09:00:00Z", now)).toBe("3 hr ago");
    expect(age("2026-12-17T12:00:00Z", now)).toBe("2 days ago");
  });
  it("offers later today, tomorrow and next week, all in the future", () => {
    const now = new Date("2026-12-19T12:00:00");
    const [later, tomorrow, week] = snoozeChoices(now);
    expect(later.until.getTime() - now.getTime()).toBe(4 * 3600_000);
    expect(tomorrow.until.getDate()).toBe(20);
    expect(week.until.getDay()).toBe(1);
    expect(week.until.getTime()).toBeGreaterThan(tomorrow.until.getTime());
  });
  it("marks urgent loudest", () => {
    expect(priorityTone("urgent")).toBe("bad");
    expect(priorityTone("high")).toBe("warn");
    expect(priorityTone("low")).toBe("neutral");
  });
});
