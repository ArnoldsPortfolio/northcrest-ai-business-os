import { describe, expect, it } from "vitest";
import { camel, snake } from "../adapters/api-billing-adapter";
import { MockBillingAdapter } from "../adapters/mock-billing-adapter";
import { type RawInvoice, addDays, nextRun, receivableRow } from "../engine";
import { dueText, usd } from "../format";
import { matchesPayable, matchesReceivable, sortReceivables } from "../lists";

const TODAY = "2031-03-12";

function raw(over: Partial<RawInvoice> = {}): RawInvoice {
  return {
    id: "a",
    number: "INV-1",
    title: "Job",
    contactId: "c",
    customer: "Dana",
    email: "d@example.com",
    status: "sent",
    total: 100,
    balance: 100,
    dueOn: "2031-03-30",
    viewed: false,
    owner: "Jordan",
    disputeReason: null,
    remindersOn: true,
    lastReminderAt: null,
    payLink: null,
    sentAt: null,
    failedPayments: 0,
    ...over,
  };
}

describe("invoice state", () => {
  it("works out overdue from the due date and keeps disputes visible", () => {
    expect(receivableRow(raw(), TODAY).state).toBe("sent");
    expect(receivableRow(raw({ dueOn: "2031-03-01" }), TODAY)).toMatchObject({ state: "overdue", daysOverdue: 11 });
    expect(receivableRow(raw({ status: "disputed", dueOn: "2031-03-01" }), TODAY).state).toBe("disputed");
    expect(receivableRow(raw({ status: "partially_paid", balance: 40 }), TODAY).state).toBe("partially_paid");
    expect(receivableRow(raw({ balance: 0 }), TODAY).state).toBe("paid");
  });

  it("picks the next action and flags missing details", () => {
    expect(receivableRow(raw({ status: "draft" }), TODAY).nextAction.key).toBe("send");
    expect(receivableRow(raw({ dueOn: "2031-03-01" }), TODAY).nextAction.key).toBe("remind");
    const missing = receivableRow(raw({ dueOn: null }), TODAY);
    expect(missing.flags[0].key).toBe("missing_info");
    expect(missing.nextAction.key).toBe("fix");
  });

  it("steps recurring dates and formats due text", () => {
    expect(nextRun("2031-01-31", "monthly")).toBe("2031-02-28");
    expect(addDays("2031-03-12", 7)).toBe("2031-03-19");
    expect(dueText("2031-03-15", TODAY, 0)).toBe("Due in 3 days");
    expect(dueText("2031-03-01", TODAY, 11)).toBe("11 days overdue");
    expect(usd(1284.5)).toBe("$1,284.50");
  });
});

describe("list filters and sorting", () => {
  const rows = [
    receivableRow(raw({ id: "1", customer: "Zed", total: 500, balance: 500, dueOn: "2031-03-01" }), TODAY),
    receivableRow(raw({ id: "2", customer: "Amy", total: 50, balance: 50, dueOn: "2031-03-14" }), TODAY),
    receivableRow(raw({ id: "3", customer: "Bo", status: "draft" }), TODAY),
  ];
  it("filters by status buckets", () => {
    expect(rows.filter((r) => matchesReceivable(r, "overdue")).map((r) => r.id)).toEqual(["1"]);
    expect(rows.filter((r) => matchesReceivable(r, "due_soon")).map((r) => r.id)).toEqual(["2"]);
    expect(rows.filter((r) => matchesReceivable(r, "open")).map((r) => r.id)).toEqual(["1", "2"]);
    expect(rows.filter((r) => matchesReceivable(r, "draft")).map((r) => r.id)).toEqual(["3"]);
  });
  it("sorts by customer, amount and due date", () => {
    expect(sortReceivables(rows, "name", "asc").map((r) => r.customer)).toEqual(["Amy", "Bo", "Zed"]);
    expect(sortReceivables(rows, "amount", "desc")[0].id).toBe("1");
    expect(sortReceivables(rows, "due", "asc")[0].id).toBe("1");
  });
  it("has a payable filter for attention", () => {
    expect(
      matchesPayable(
        {
          flags: [{ key: "duplicate", label: "", detail: "" }],
          state: "received",
          status: "received",
          dueSoon: false,
          daysOverdue: 0,
        } as never,
        "attention",
      ),
    ).toBe(true);
  });
});

describe("the api adapter's key mapping", () => {
  it("maps snake case to camel case and back, and leaves reason counts alone", () => {
    expect(camel({ due_on: "x", items: [{ next_action: { key: "a" } }], needs_attention: { reasons: { failed_payment: 2 } } })).toEqual({
      dueOn: "x",
      items: [{ nextAction: { key: "a" } }],
      needsAttention: { reasons: { failed_payment: 2 } },
    });
    expect(snake({ sendNow: true, onlinePayment: false })).toEqual({ send_now: true, online_payment: false });
  });
});

describe("the demo desk", () => {
  it("totals the dashboard cards from the same rows the lists show", async () => {
    const desk = new MockBillingAdapter();
    const dash = await desk.dashboard();
    const rows = await desk.receivables();
    const overdue = rows.filter((r) => r.daysOverdue > 0 && !["draft", "paid"].includes(r.state));
    expect(dash.cards.overdue.amount).toBe(overdue.reduce((t, r) => t + r.balance, 0));
    expect(dash.cards.outstanding.invoiced - dash.cards.outstanding.paid).toBeCloseTo(dash.cards.outstanding.amount, 2);
    expect(dash.cards.needsAttention.count).toBeGreaterThan(0);
  });

  it("creates, sends, takes a deposit and a final payment, and stops reminders", async () => {
    const desk = new MockBillingAdapter();
    const [contact] = (await desk.sources()).contacts;
    const made = await desk.createInvoice({
      contactId: contact.id,
      title: "Job",
      amount: 300,
      netDays: 3,
      sendNow: true,
      onlinePayment: true,
    });
    expect(made.invoice.state).toBe("sent");
    expect(made.invoice.payLink).toContain("/i/");
    const deposit = await desk.recordPayment(made.invoice.id, { amount: 100, kind: "deposit", method: "card" });
    expect(deposit.invoice.state).toBe("partially_paid");
    await expect(desk.recordPayment(made.invoice.id, { amount: 999, kind: "final", method: "card" })).rejects.toThrow(/more than/);
    const paid = await desk.recordPayment(made.invoice.id, { amount: 200, kind: "final", method: "bank" });
    expect(paid.invoice).toMatchObject({ state: "paid", balance: 0, remindersOn: false });
    await expect(desk.remind(made.invoice.id)).rejects.toThrow(/already paid/);
    const run = await desk.runAutomations();
    const detail = await desk.receivable(made.invoice.id);
    expect(detail.events.filter((e) => e.event === "Reminder queued")).toHaveLength(0);
    expect(run.message).toMatch(/^Ran now/);
  });

  it("does not let a payment or a reminder quietly close a dispute", async () => {
    const desk = new MockBillingAdapter();
    const disputed = (await desk.receivables()).find((r) => r.state === "disputed");
    expect(disputed).toBeTruthy();
    const id = (disputed as { id: string }).id;
    await expect(desk.remind(id)).rejects.toThrow(/disputed/);
    await expect(desk.recordPayment(id, { amount: 350, kind: "final", method: "card" })).rejects.toThrow(/dispute/i);
    await expect(desk.resolveDispute(id, { outcome: "keep", note: "" })).rejects.toThrow();
    const resolved = await desk.resolveDispute(id, { outcome: "credit", creditAmount: 50, note: "Goodwill" });
    expect(resolved.invoice).toMatchObject({ balance: 300 });
  });

  it("holds a duplicate until a person reviews it, then lets it go through", async () => {
    const desk = new MockBillingAdapter();
    const list = await desk.payables();
    const dup = list.find((p) => p.flags.some((f) => f.key === "duplicate"));
    expect(dup).toBeTruthy();
    const id = (dup as { id: string }).id;
    await desk.submit(id).catch(() => null);
    await expect(desk.approve(id)).rejects.toThrow(/duplicate/i);
    await expect(desk.reviewFlag(id, "duplicate", "")).rejects.toThrow();
    await desk.reviewFlag(id, "duplicate", "Different order");
    expect((await desk.approve(id)).invoice.status).toBe("scheduled");
  });

  it("flags a total that does not match the purchase order, and offers uncertain payments for review", async () => {
    const desk = new MockBillingAdapter();
    const mismatch = (await desk.payables()).find((p) => p.flags.some((f) => f.key === "mismatch"));
    expect(mismatch?.matchedTo).toContain("PO-2050");
    const review = await desk.review();
    const payment = review.find((item) => item.kind === "payment");
    expect(payment?.suggestion?.verdict).toBe("confident");
    await desk.runAutomations();
    expect((await desk.review()).some((item) => item.kind === "payment")).toBe(true);
    const done = await desk.reconcile(payment?.id as string, payment?.suggestion?.matches[0].invoiceId as string);
    expect(done.invoice.state).toBe("paid");
  });

  it("captures a supplier invoice from text and routes it to an approver", async () => {
    const desk = new MockBillingAdapter();
    const made = await desk.capture({
      text: "From: Cascade Supply Co.\nInvoice No: INV-9001\nPO: PO-2041\nDue date: 2031-05-01\nTotal due: $1,284.50",
    });
    expect(made.invoice).toMatchObject({ supplier: "Cascade Supply Co.", number: "INV-9001", amount: 1284.5, status: "awaiting_approval" });
    expect(made.invoice.matchedTo).toBe("PO PO-2041");
  });

  it("keeps invoiced, paid and expected apart on the cash timeline", async () => {
    const desk = new MockBillingAdapter();
    const cash = await desk.cash(30);
    const expectedFromItems = cash.days
      .flatMap((d) => d.incoming.items)
      .concat(cash.overdue.incoming.items)
      .reduce((t, i) => t + i.amount, 0);
    expect(Math.round(expectedFromItems * 100) / 100).toBe(cash.totals.incomingExpected);
    expect(cash.totals.incomingPaid).toBeGreaterThan(0);
    const partial = cash.days.flatMap((d) => d.incoming.items).find((item) => item.number === "INV-1102");
    expect(partial?.amount).toBe(2700);
  });
});
