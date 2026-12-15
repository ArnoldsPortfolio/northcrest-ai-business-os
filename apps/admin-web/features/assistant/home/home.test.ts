import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { HomeHero } from "./HomeHero";
import { canSeeMoney } from "./access";
import { HOME_CHIPS, quickTarget, showAssistantThread } from "./actions";
import { figureText, leadsToday, owedTotal, quotesOutTotal } from "./glance";
import { dayPart, firstName, greetingLine } from "./greeting";

describe("home greeting", () => {
  it("uses the time of day and the first name", () => {
    expect(dayPart(new Date("2026-12-15T08:00:00"))).toBe("morning");
    expect(dayPart(new Date("2026-12-15T13:00:00"))).toBe("afternoon");
    expect(dayPart(new Date("2026-12-15T19:00:00"))).toBe("evening");
    expect(firstName("Jordan Hale")).toBe("Jordan");
    expect(greetingLine("Jordan Hale", new Date("2026-12-15T08:00:00"))).toBe("Good morning, Jordan");
  });
});

describe("glance figures", () => {
  it("counts today's leads and outstanding money, and says when a figure is missing", () => {
    const now = new Date("2026-12-15T15:00:00");
    expect(leadsToday([{ created_at: "2026-12-15T12:00:00" }, { created_at: "2026-12-14T12:00:00" }], now)).toBe(1);
    expect(leadsToday(null, now)).toBeNull();
    expect(
      quotesOutTotal([
        { status: "needs_review", total_amount: "6800.00" },
        { status: "accepted", total_amount: "10" },
      ]),
    ).toBe(6800);
    expect(quotesOutTotal([])).toBe(0);
    expect(quotesOutTotal([{ status: "needs_review", total_amount: null }])).toBeNull();
    expect(
      owedTotal([
        { status: "open", balance_amount: "1250" },
        { status: "paid", balance_amount: "40" },
      ]),
    ).toBe(1250);
    expect(figureText(null, true)).toBe("not recorded");
    expect(canSeeMoney("technician")).toBe(false);
    expect(canSeeMoney("owner")).toBe(true);
  });
});

describe("home actions", () => {
  it("asks the assistant or opens the matching page", () => {
    expect(quickTarget("call-list", true)).toEqual({ send: "Who is on the call list?" });
    expect(quickTarget("follow-up", true)).toEqual({ send: "Which quotes should I follow up?" });
    expect(quickTarget("jobs", true)).toEqual({ href: "/dispatch" });
    expect(quickTarget("invoice", true)).toEqual({ href: "/invoices" });
    expect(quickTarget("invoice", false)).toEqual({ send: "Which invoices are unpaid?" });
    expect(showAssistantThread(0, false, false)).toBe(false);
    expect(showAssistantThread(0, true, false)).toBe(true);
    expect(showAssistantThread(1, false, false)).toBe(true);
  });

  it("renders the approved empty home and hides money the role cannot see", () => {
    const html = renderToStaticMarkup(
      createElement(HomeHero, {
        hello: "Good morning, Jordan",
        glance: { leadsToday: 2, quotesOut: 6800, owed: 1250 },
        loading: false,
        showOwed: false,
        onQuick: () => undefined,
        onChip: () => undefined,
        chips: HOME_CHIPS,
      }),
    );
    expect(html).toContain("Good morning, Jordan");
    expect(html).toContain("what should we close today?");
    expect(html).toContain("Call list");
    expect(html).toContain("Today&#x27;s jobs");
    expect(html).toContain("Who needs a callback?");
    expect(html).not.toContain("Owed");
    expect(html).toContain('aria-label="Suggestions"');
  });
});
