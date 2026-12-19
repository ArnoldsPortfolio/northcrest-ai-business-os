import { describe, expect, it } from "vitest";
import { MockBillingAdapter } from "../adapters/mock-billing-adapter";
import {
  applyScenario,
  averageMonthlyRevenue,
  budgetStatus,
  burn,
  complianceState,
  costRecords,
  marginByMonth,
  monthlyPayment,
  profitability,
  readReceipt,
} from "../finance";
import { DEFAULT_FORECAST, buildClose, buildForecast } from "../insights";
import type { Expense, Payable, Receivable } from "../types";

const TODAY = "2031-03-12";

const expense = (over: Partial<Expense> = {}): Expense => ({
  id: "e1",
  spentOn: "2031-03-05",
  vendor: "Ridgeline",
  description: "",
  amount: 100,
  category: "Materials",
  status: "approved",
  source: "manual",
  contactId: null,
  contactName: "",
  invoiceId: null,
  invoiceNumber: "",
  submittedBy: "A",
  decidedBy: "B",
  decidedAt: null,
  rejectReason: "",
  ownerOnly: false,
  ...over,
});
const bill = (over: Partial<Payable> = {}): Payable =>
  ({
    id: "b1",
    supplier: "Cascade",
    number: "B-1",
    amount: 200,
    dueOn: "2031-03-20",
    receivedOn: "2031-03-04",
    scheduledFor: null,
    paidOn: null,
    state: "awaiting_approval",
    flags: [],
    category: "Materials",
    daysOverdue: 0,
    ...over,
  }) as unknown as Payable;
const invoice = (over: Partial<Receivable> = {}): Receivable =>
  ({
    id: "i1",
    number: "INV-1",
    title: "Job",
    customer: "Dana",
    contactId: "c1",
    state: "sent",
    total: 1000,
    balance: 1000,
    paid: 0,
    dueOn: "2031-03-30",
    daysOverdue: 0,
    issuedOn: "2031-03-01",
    paidOn: null,
    flags: [],
    ...over,
  }) as unknown as Receivable;

describe("receipts", () => {
  it("reads the vendor, total and date and leaves a missing total empty", () => {
    expect(readReceipt("Ridgeline Hardware\n2031-03-03\nTotal: $48.20")).toEqual({
      vendor: "Ridgeline Hardware",
      amount: 48.2,
      spentOn: "2031-03-03",
    });
    expect(readReceipt("Thanks for shopping").amount).toBe(0);
  });
});

describe("costs", () => {
  it("counts approved expenses and bills, and says why anything else is left out", () => {
    const { costs, left } = costRecords(
      [expense(), expense({ id: "e2", status: "submitted" }), expense({ id: "e3", status: "rejected" })],
      [bill(), bill({ id: "b2", flags: [{ key: "duplicate", label: "Possible duplicate", detail: "x" }] })],
    );
    expect(costs.map((cost) => cost.id)).toEqual(["e1", "b1"]);
    expect(left.map((item) => item.reason)).toEqual([
      "Waiting for approval, so not counted yet.",
      "Possible duplicate, so not counted twice.",
    ]);
  });
});

describe("budget vs actual", () => {
  const budgets = [{ category: "Materials", monthlyAmount: 1000, alertAtPct: 80 }];
  const view = (spend: number) => budgetStatus(budgets, costRecords([expense({ amount: spend })], []).costs, TODAY).lines[0];

  it("is on track, near the limit, or over, and explains each", () => {
    expect(view(300).status).toBe("ok");
    expect(view(850)).toMatchObject({ status: "near", pct: 85 });
    expect(view(850).why).toContain("past your 80% alert");
    const over = view(1200);
    expect(over.status).toBe("over");
    expect(over.why).toContain("$200 over");
    expect(over.refs).toHaveLength(1);
  });

  it("warns when the pace will pass the budget before it has", () => {
    expect(view(500).why).toContain("At this pace");
    expect(view(100).why).not.toContain("At this pace");
  });

  it("lists categories that have spending but no budget, and ignores other months", () => {
    const result = budgetStatus(
      budgets,
      costRecords([expense({ category: "Office", amount: 40 }), expense({ id: "old", spentOn: "2031-02-10", amount: 900 })], []).costs,
      TODAY,
    );
    expect(result.unbudgeted).toEqual([{ category: "Office", spent: 40 }]);
    expect(result.lines[0].spent).toBe(0);
  });
});

describe("margin, burn and runway", () => {
  it("works out gross margin from direct costs only", () => {
    const { costs } = costRecords([expense({ amount: 300 }), expense({ id: "o", category: "Software", amount: 100 })], []);
    const march = marginByMonth([invoice()], costs, TODAY).at(-1);
    expect(march).toMatchObject({ revenue: 1000, direct: 300, other: 100, margin: 70, partial: true });
  });

  it("shows runway only when cash is typed and money is running out", () => {
    const { costs } = costRecords(
      [expense({ spentOn: "2031-02-10", amount: 1500 }), expense({ id: "x", spentOn: "2031-01-10", amount: 1500 })],
      [],
    );
    const paid = invoice({ state: "paid", paidOn: "2031-02-15", total: 500, balance: 0 });
    expect(burn([paid], costs, TODAY, null).runwayMonths).toBeNull();
    const withCash = burn([paid], costs, TODAY, 5000);
    expect(withCash.spend).toBe(1500);
    expect(withCash.netBurn).toBeCloseTo(1500 - 500 / 3, 1);
    expect(withCash.runwayMonths).toBeGreaterThan(3);
    expect(burn([invoice({ state: "paid", paidOn: "2031-02-15", total: 9000, balance: 0 })], costs, TODAY, 5000).note).toContain(
      "not running down",
    );
    expect(burn([], [], TODAY, 5000).note).toContain("No approved costs");
  });
});

describe("profit by customer and job", () => {
  it("subtracts only the costs tied to that customer or job and reports the rest", () => {
    const tied = expense({ id: "t", amount: 250, contactId: "c1", invoiceId: "i1" });
    const loose = expense({ id: "l", amount: 80 });
    const { costs } = costRecords([tied, loose], [bill()]);
    const result = profitability([invoice(), invoice({ id: "i2", customer: "Elena", contactId: "c2", total: 400 })], costs);
    expect(result.customers.find((row) => row.name === "Dana")).toMatchObject({ revenue: 1000, cost: 250, profit: 750, margin: 75 });
    expect(result.customers.find((row) => row.name === "Elena")?.cost).toBe(0);
    expect(result.jobs).toHaveLength(1);
    expect(result.jobs[0].name).toContain("INV-1");
    expect(result.untied).toBe(280);
  });
});

describe("what-if scenarios", () => {
  const base = buildForecast([invoice({ dueOn: "2031-03-20" })], [], TODAY, { ...DEFAULT_FORECAST, opening: 1000 });

  it("a hire costs the same each week from the start week", () => {
    const result = applyScenario(base, { hire: { monthlyCost: 5200, startWeek: 2 } }, 0, 1000);
    expect(result.lines).toHaveLength(11);
    expect(result.lines[0]).toMatchObject({ week: 2, amount: 1200, direction: "out" });
    expect(result.net).toBeCloseTo(base.net - 11 * 1200, 2);
    expect(result.notes[0]).toContain("adds no new work");
  });

  it("a loan brings the money in once and then pays it back with interest", () => {
    expect(monthlyPayment(12000, 0, 12)).toBe(1000);
    expect(monthlyPayment(10000, 12, 12)).toBeCloseTo(888.49, 2);
    const result = applyScenario(base, { loan: { amount: 12000, annualRatePct: 0, months: 12, startWeek: 0 } }, 0, 1000);
    expect(result.lines.filter((line) => line.direction === "in")).toHaveLength(1);
    expect(result.lines.filter((line) => line.direction === "out").length).toBeGreaterThan(1);
    expect(result.weeks[0].inflow).toBe(base.weeks[0].inflow + 12000);
  });

  it("a price rise adds money after the usual wait, and a cut takes it away", () => {
    const up = applyScenario(base, { price: { pct: 10, startWeek: 0 } }, 4000, null);
    expect(up.net).toBeGreaterThan(base.net);
    expect(up.weeks[0].inflow).toBe(base.weeks[0].inflow);
    expect(up.weeks[1].inflow).toBe(base.weeks[1].inflow);
    expect(up.weeks[2].inflow).toBeGreaterThan(base.weeks[2].inflow);
    expect(applyScenario(base, { price: { pct: -10, startWeek: 0 } }, 4000, null).net).toBeLessThan(base.net);
    expect(up.notes[0]).toContain("not modeled");
  });

  it("changes nothing when nothing is switched on, and keeps a running balance when cash is given", () => {
    const none = applyScenario(base, {}, 0, 1000);
    expect(none.net).toBe(base.net);
    expect(none.weeks[12].running).toBeCloseTo(1000 + base.net, 2);
    expect(applyScenario(base, {}, 0, null).lowest).toBeNull();
  });

  it("averages the last three full months of revenue", () => {
    const rows = [
      invoice({ issuedOn: "2031-02-03", total: 900 }),
      invoice({ id: "b", issuedOn: "2031-01-03", total: 600 }),
      invoice({ id: "c", issuedOn: "2030-12-03", total: 300 }),
      invoice({ id: "d", issuedOn: "2031-03-02", total: 9999 }),
    ];
    expect(averageMonthlyRevenue(rows, TODAY)).toBe(600);
  });
});

describe("compliance dates", () => {
  const item = (dueOn: string, done = false) => ({ id: "c", title: "Filing", kind: "tax" as const, dueOn, note: "", done, doneAt: null });
  it("is overdue, due soon, later or done", () => {
    expect(complianceState(item("2031-03-01"), TODAY)).toBe("overdue");
    expect(complianceState(item("2031-04-01"), TODAY)).toBe("soon");
    expect(complianceState(item("2031-06-01"), TODAY)).toBe("later");
    expect(complianceState(item("2031-03-01", true), TODAY)).toBe("done");
  });

  it("adds expenses and near compliance dates to the month-end checklist", () => {
    const close = buildClose([], [], [], TODAY, {
      expenses: [expense({ status: "submitted" })],
      compliance: [item("2031-03-01"), item("2031-09-01")],
    });
    expect(close.tasks.find((task) => task.key === "expenses")?.count).toBe(1);
    expect(close.tasks.find((task) => task.key === "compliance")?.count).toBe(1);
    const clean = buildClose([], [], [], TODAY, { expenses: [], compliance: [item("2031-03-01", true)] });
    expect(clean.tasks.find((task) => task.key === "compliance")?.done).toBe(true);
  });
});

describe("expenses in the demo desk", () => {
  it("submits from a receipt, refuses a vague one, and needs a reason to reject", async () => {
    const port = new MockBillingAdapter();
    const made = await port.createExpense({ text: "Ridgeline Hardware\nTotal: $48.20", category: "Office" });
    expect(made.expense).toMatchObject({ status: "submitted", amount: 48.2, source: "receipt", category: "Office" });
    await expect(port.createExpense({ text: "Ridgeline Hardware\nthank you" })).rejects.toThrow("total");
    await expect(port.rejectExpense(made.expense.id, "")).rejects.toThrow("reason");
    const rejected = await port.rejectExpense(made.expense.id, "Personal purchase");
    expect(rejected.expense).toMatchObject({ status: "rejected", rejectReason: "Personal purchase" });
    await expect(port.approveExpense(made.expense.id)).rejects.toThrow("already decided");
    await expect(port.updateExpense(made.expense.id, { category: "Office" })).rejects.toThrow("waiting for approval");
  });

  it("keeps a history of decisions and ties an expense to a job", async () => {
    const port = new MockBillingAdapter();
    const first = (await port.expenses()).items.find((row) => row.status === "submitted");
    expect(first?.ownerOnly).toBe(true);
    const done = await port.approveExpense(first?.id as string);
    expect(done.expense.events.map((event) => event.event)).toContain("Approved");
    const next = await port.createExpense({ vendor: "Ridgeline", amount: 20 });
    const tied = await port.updateExpense(next.expense.id, { invoiceId: "inv-2", category: "Subcontractors" });
    expect(tied.expense).toMatchObject({ invoiceNumber: "INV-1102", category: "Subcontractors" });
    const audit = await port.audit();
    expect(audit.some((row) => row.kind === "expense" && row.event === "Approved")).toBe(true);
  });

  it("checks budgets, and records compliance changes", async () => {
    const port = new MockBillingAdapter();
    await expect(port.saveBudgets([{ category: "Nonsense", monthlyAmount: 5, alertAtPct: 80 }])).rejects.toThrow("category");
    await expect(port.saveBudgets([{ category: "Office", monthlyAmount: 5, alertAtPct: 20 }])).rejects.toThrow("50 and 100");
    const saved = await port.saveBudgets([{ category: "Office", monthlyAmount: 120, alertAtPct: 90 }]);
    expect(saved.items).toEqual([{ category: "Office", monthlyAmount: 120, alertAtPct: 90 }]);
    const added = await port.addCompliance({ title: "Workers comp audit", kind: "insurance", dueOn: "2031-05-01" });
    const id = added.items.find((row) => row.title === "Workers comp audit")?.id as string;
    expect((await port.completeCompliance(id, true)).items.find((row) => row.id === id)?.done).toBe(true);
    const audit = await port.audit();
    expect(audit.some((row) => row.kind === "budget" && row.event === "Budget set")).toBe(true);
    expect(audit.some((row) => row.kind === "compliance" && row.event === "Marked done")).toBe(true);
  });

  it("sets a supplier bill's category without wiping review decisions", async () => {
    const port = new MockBillingAdapter();
    const bills = await port.payables();
    const target = bills.find((row) => row.number === "INV-8841");
    expect(target?.category).toBe("Materials");
    const changed = await port.updatePayable(target?.id as string, { category: "Tools & equipment" });
    expect(changed.invoice.category).toBe("Tools & equipment");
    expect(changed.invoice.events.map((event) => event.event)).toContain("Category set");
    expect(changed.invoice.events.map((event) => event.event)).not.toContain("Details updated");
  });
});
