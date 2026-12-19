import { describe, expect, it } from "vitest";
import { MockBillingAdapter } from "../adapters/mock-billing-adapter";
import {
  DEFAULT_FORECAST,
  agingPayables,
  agingReceivables,
  buildClose,
  buildForecast,
  buildKpis,
  buildSummary,
  findAnomalies,
  slowPayers,
} from "../insights";

async function load() {
  const port = new MockBillingAdapter();
  const [receivables, payables, review, dash] = await Promise.all([port.receivables(), port.payables(), port.review(), port.dashboard()]);
  return { port, receivables, payables, review, today: dash.today };
}

describe("aging", () => {
  it("puts every open invoice in one bucket and the buckets add up", async () => {
    const { receivables, payables } = await load();
    const aging = agingReceivables(receivables);
    expect(aging.totals.reduce((a, b) => a + b, 0)).toBeCloseTo(aging.total, 2);
    expect(aging.totals[1]).toBe(990);
    expect(aging.rows.find((row) => row.name === "Dana Whitfield")?.total).toBe(990);
    expect(agingPayables(payables).total).toBeCloseTo(5837.7, 2);
  });
});

describe("payment habits", () => {
  it("finds the customer who pays late and explains it", async () => {
    const { receivables } = await load();
    const slow = slowPayers(receivables);
    expect(slow.map((item) => item.customer)).toEqual(["Dana Whitfield"]);
    expect(slow[0].averageLate).toBe(20);
    expect(slow[0].reason).toContain("2 invoices");
    expect(slow[0].refs).toHaveLength(2);
  });
});

describe("key numbers", () => {
  it("shows how each is worked out and which invoices are behind it", async () => {
    const { receivables, payables, today } = await load();
    const { kpis, trend } = buildKpis(receivables, payables, today);
    const dso = kpis.find((item) => item.key === "dso");
    expect(dso?.value).toBeGreaterThan(0);
    expect(dso?.how).toContain("÷");
    expect(dso?.refs.length).toBeGreaterThan(0);
    expect(trend).toHaveLength(6);
    expect(kpis.find((item) => item.key === "capital")?.value).toBeCloseTo(4675 - 5837.7, 2);
  });
});

describe("13-week forecast", () => {
  it("counts each invoice once and says why it falls in its week", async () => {
    const { receivables, payables, today } = await load();
    const base = buildForecast(receivables, payables, today, DEFAULT_FORECAST);
    expect(base.weeks).toHaveLength(13);
    const placed = base.weeks.flatMap((week) => week.items);
    expect(new Set(placed.map((item) => `${item.kind}-${item.id}`)).size).toBe(placed.length);
    expect(placed.every((item) => item.why.length > 0)).toBe(true);
    const reasons = base.left.map((item) => item.reason).join(" ");
    expect(reasons).toContain("dispute");
    expect(reasons).toContain("duplicate");
    expect(reasons).toContain("No due date");
  });

  it("moves money out when customers pay later and never changes the total owed", async () => {
    const { receivables, payables, today } = await load();
    const base = buildForecast(receivables, payables, today, DEFAULT_FORECAST);
    const late = buildForecast(receivables, payables, today, { ...DEFAULT_FORECAST, lateDays: 30 });
    expect(late.inflow).toBeLessThanOrEqual(base.inflow);
    expect(late.outflow).toBe(base.outflow);
    const firstFour = (f: typeof base) => f.weeks.slice(0, 4).reduce((a, w) => a + w.inflow, 0);
    expect(firstFour(late)).toBeLessThan(firstFour(base));
  });

  it("only shows a running balance when cash on hand is given", async () => {
    const { receivables, payables, today } = await load();
    expect(buildForecast(receivables, payables, today, DEFAULT_FORECAST).lowest).toBeNull();
    const withCash = buildForecast(receivables, payables, today, { ...DEFAULT_FORECAST, opening: 1000 });
    expect(withCash.weeks[12].running).toBeCloseTo(1000 + withCash.net, 2);
    expect(withCash.lowest).not.toBeNull();
  });

  it("counts a disputed invoice only when asked to", async () => {
    const { receivables, payables, today } = await load();
    const off = buildForecast(receivables, payables, today, DEFAULT_FORECAST);
    const on = buildForecast(receivables, payables, today, { ...DEFAULT_FORECAST, includeDisputed: true });
    expect(on.inflow - off.inflow).toBe(350);
  });
});

describe("unusual items", () => {
  it("explains a bill far above the supplier's usual amount and a duplicate in plain words", async () => {
    const { receivables, payables } = await load();
    const found = findAnomalies(receivables, payables);
    const redline = found.filter((item) => item.who === "Redline Parts Wholesale");
    expect(redline.length).toBeGreaterThan(0);
    expect(redline.some((item) => item.reasons.some((reason) => reason.includes("times what Redline Parts Wholesale usually bills")))).toBe(
      true,
    );
    expect(found.some((item) => item.reasons.some((reason) => reason.startsWith("Possible duplicate")))).toBe(true);
    expect(found.every((item) => item.reasons.length > 0)).toBe(true);
  });
});

describe("month-end and summary", () => {
  it("lists tasks with owners and is done only when nothing is left", async () => {
    const { receivables, payables, review, today } = await load();
    const close = buildClose(receivables, payables, review, today);
    const approve = close.tasks.find((task) => task.key === "approve");
    expect(approve?.done).toBe(false);
    expect(approve?.owner).not.toBe("");
    expect(close.tasks.find((task) => task.key === "disputes")?.count).toBe(1);
    expect(close.done).toBe(close.tasks.filter((task) => task.count === 0).length);
    const empty = buildClose([], [], [], today);
    expect(empty.done).toBe(empty.tasks.length);
  });

  it("writes a summary where every line links to its records", async () => {
    const { receivables, payables, review, today } = await load();
    const forecast = buildForecast(receivables, payables, today, DEFAULT_FORECAST);
    const summary = buildSummary(receivables, payables, review, forecast, today);
    expect(summary.lines.length).toBeGreaterThanOrEqual(4);
    expect(summary.lines.every((line) => line.go.section && line.source)).toBe(true);
    expect(summary.lines[0].text).toContain("$4,675");
  });
});

describe("audit history", () => {
  it("records what a person does", async () => {
    const { port } = await load();
    await port.remind("inv-1");
    const items = await port.audit();
    expect(items.some((item) => item.event.startsWith("Reminder") && item.who === "Dana Whitfield")).toBe(true);
    expect(items.some((item) => item.automated)).toBe(true);
  });
});
