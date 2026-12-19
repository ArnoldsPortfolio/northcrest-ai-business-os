import { describe, expect, it } from "vitest";
import {
  CARDS,
  NO_FILTERS,
  age,
  dayValue,
  drillPath,
  dueLabel,
  endOfDay,
  fillTemplate,
  filtersFromParams,
  followUpLabel,
  formatMinutes,
  guessServers,
  localInputValue,
  presetRange,
  priorityTone,
  serverDetail,
  sinceLabel,
  snoozeChoices,
  threadsPath,
  toParams,
  waited,
} from "./mail";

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

describe("waiting and follow-up labels", () => {
  it("says how long a conversation has waited, without the word ago", () => {
    const now = new Date("2026-12-19T12:00:00Z");
    expect(waited("2026-12-19T06:00:00Z", now)).toBe("6 hr");
    expect(waited("2026-12-16T12:00:00Z", now)).toBe("3 days");
  });
  it("labels a follow-up as upcoming or overdue, and nothing when none is set", () => {
    expect(followUpLabel(null, false)).toBe("");
    expect(followUpLabel("2026-12-22T17:00:00", false)).toMatch(/^Follow up /);
    expect(followUpLabel("2026-12-22T17:00:00", true)).toMatch(/^Follow-up was due /);
  });
  it("turns a date box value into the end of that working day and back", () => {
    expect(dayValue(null)).toBe("");
    expect(dayValue(endOfDay("2026-12-22"))).toMatch(/^2026-12-2[23]$/);
  });
});

describe("summary baseline", () => {
  it("names the time for today and the date for earlier days", () => {
    const now = new Date("2026-12-19T15:00:00");
    expect(sinceLabel("2026-12-19T09:30:00", now)).toMatch(/^since \d/);
    expect(sinceLabel("2026-12-19T09:30:00", now)).not.toContain(",");
    expect(sinceLabel("2026-12-17T09:30:00", now)).toContain(",");
  });
});

describe("quick replies and tasks", () => {
  const thread = { contact_name: "Priya Nair", contact_email: "p@x.test", subject: "Leak", account_label: "Main office" } as Parameters<
    typeof fillTemplate
  >[1];
  it("fills in the details and leaves unknown words alone", () => {
    expect(fillTemplate("Hi {{first_name}}, re {{ subject }} from {{my_name}} at {{account}}. {{mystery}}", thread, "Jordan")).toBe(
      "Hi Priya, re Leak from Jordan at Main office. {{mystery}}",
    );
    expect(fillTemplate("Hi {{first_name}}", { ...thread, contact_name: "" }, "Jordan")).toBe("Hi there");
  });
  it("labels due dates", () => {
    expect(dueLabel(null)).toBe("No due date");
    expect(dueLabel("2026-12-25T17:00:00Z")).toMatch(/^Due /);
  });
  it("writes a value a date-and-time box accepts", () => {
    expect(localInputValue(new Date(2026, 11, 5, 9, 7))).toBe("2026-12-05T09:07");
  });
});

describe("analytics helpers", () => {
  it("writes times people can read, and a dash for nothing", () => {
    expect(formatMinutes(null)).toBe("—");
    expect(formatMinutes(12.4)).toBe("12 min");
    expect(formatMinutes(90)).toBe("1 hr 30 min");
    expect(formatMinutes(120)).toBe("2 hr");
    expect(formatMinutes(27 * 60)).toBe("1 day 3 hr");
    expect(formatMinutes(48 * 60)).toBe("2 days");
  });
  it("ends a preset range today and counts today as day one", () => {
    const today = new Date(2026, 11, 19);
    expect(presetRange(7, today)).toEqual({ since: "2026-12-13", until: "2026-12-19" });
    expect(presetRange(1, today)).toEqual({ since: "2026-12-19", until: "2026-12-19" });
  });
  it("asks for the conversations behind a number with the same range", () => {
    expect(drillPath({ metric: "open", owner: "unassigned", label: "x" }, "2026-12-01", "2026-12-19")).toBe(
      "/v1/mail/analytics/conversations?metric=open&since=2026-12-01&until=2026-12-19&owner=unassigned",
    );
    expect(drillPath({ metric: "volume", day: "2026-12-05", label: "x" }, "a", "b")).toContain("day=2026-12-05");
  });
});

describe("server messages", () => {
  it("reads the detail the server sent, and nothing for anything else", () => {
    expect(serverDetail(new Error('{"detail":"Email is for owners."}'))).toBe("Email is for owners.");
    expect(serverDetail(new Error("plain failure"))).toBe("");
    expect(serverDetail(new Error('{"detail":[1]}'))).toBe("");
  });
});

describe("mailbox server guesses", () => {
  it("builds imap and smtp names from the domain and stays blank until there is one", () => {
    expect(guessServers("office@shop.example")).toEqual({ imap: "imap.shop.example", smtp: "smtp.shop.example" });
    expect(guessServers("office@")).toEqual({ imap: "", smtp: "" });
    expect(guessServers("nobody")).toEqual({ imap: "", smtp: "" });
  });
});
