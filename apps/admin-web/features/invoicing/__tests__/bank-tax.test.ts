import { describe, expect, it } from "vitest";
import { MockBillingAdapter, readTerms } from "../adapters/mock-billing-adapter";
import { type Pool, decide, parseStatement } from "../bank";
import { costRecords, discountOffers } from "../finance";
import { setAside, taxCsv, taxYear } from "../tax";
import type { Expense, Payable, Receivable } from "../types";

const TODAY = "2031-03-12";
const bill = (over: Partial<Payable> = {}): Payable =>
  ({
    id: "b1",
    supplier: "Cascade",
    number: "B-1",
    amount: 1000,
    dueOn: "2031-03-30",
    receivedOn: "2031-03-08",
    scheduledFor: null,
    paidOn: null,
    state: "awaiting_approval",
    flags: [],
    category: "Materials",
    discountPct: 2,
    discountDays: 10,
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
    state: "paid",
    total: 1000,
    balance: 0,
    paid: 1000,
    dueOn: "2031-02-20",
    daysOverdue: 0,
    issuedOn: "2031-02-01",
    paidOn: "2031-02-18",
    flags: [],
    ...over,
  }) as unknown as Receivable;
const expense = (over: Partial<Expense> = {}): Expense => ({
  id: "e1",
  spentOn: "2031-02-05",
  vendor: "Ridgeline",
  description: "",
  amount: 700,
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

describe("early-pay discounts", () => {
  it("reads terms from invoice text", () => {
    expect(readTerms("Terms: 2/10 net 30")).toEqual({ discountPct: 2, discountDays: 10 });
    expect(readTerms("1.5% if paid within 15 days")).toEqual({ discountPct: 1.5, discountDays: 15 });
    expect(readTerms("Net 30")).toEqual({ discountPct: 0, discountDays: 0 });
  });

  it("shows the saving, the deadline and the yearly return, and holds a flagged bill", () => {
    const { offers, potential } = discountOffers(
      [bill(), bill({ id: "b2", flags: [{ key: "duplicate", label: "Possible duplicate", detail: "x" }] })],
      TODAY,
    );
    expect(offers[0]).toMatchObject({ id: "b1", deadline: "2031-03-18", daysLeft: 6, saving: 20 });
    expect(offers[0].annualized).toBe(62);
    expect(offers[1].hold).toBe("Review the possible duplicate first.");
    expect(potential).toBe(20);
  });

  it("counts a passed deadline as missed and ignores paid or term-less bills", () => {
    const result = discountOffers(
      [bill({ receivedOn: "2031-02-01" }), bill({ id: "p", state: "paid" }), bill({ id: "n", discountPct: 0 })],
      TODAY,
    );
    expect(result.offers).toHaveLength(0);
    expect(result.missed).toBe(1);
  });
});

describe("bank statement", () => {
  it("reads commas, brackets, US dates and skips what it cannot read", () => {
    const { lines, skipped } = parseStatement(
      'Date,Description,Amount\n2031-03-01,ACH Cascade,-640.00\n3/2/2031,"Deposit, Dana","1,250.50"\n2031-03-03,Fee,(12.00)\nnonsense',
    );
    expect(lines.map((line) => [line.postedOn, line.description, line.amount])).toEqual([
      ["2031-03-01", "ACH Cascade", -640],
      ["2031-03-02", "Deposit, Dana", 1250.5],
      ["2031-03-03", "Fee", -12],
    ]);
    expect(skipped).toEqual([{ line: "nonsense", reason: "No date found" }]);
  });

  const pool = (over: Partial<Pool> = {}): Pool => ({
    kind: "invoice",
    id: "a",
    sign: 1,
    cents: 10000,
    on: "2031-03-01",
    name: "Elena Marsh",
    label: "A",
    open: true,
    ...over,
  });
  const line = { postedOn: "2031-03-03", description: "Deposit", amount: 100 };

  it("matches only when one record fits, or the description names one", () => {
    expect(decide(line, [pool()], []).record?.id).toBe("a");
    expect(decide(line, [pool(), pool({ id: "b", name: "Dana Whitfield" })], []).record).toBeNull();
    const named = decide({ ...line, description: "Deposit Dana Whitfield" }, [pool(), pool({ id: "b", name: "Dana Whitfield" })], []);
    expect(named.record?.id).toBe("b");
    expect(decide(line, [pool()], [{ kind: "invoice", id: "a" }]).record).toBeNull();
    expect(decide({ ...line, postedOn: "2031-08-01" }, [pool()], []).reason).toContain("days from this line");
  });
});

describe("bank flow in demo mode", () => {
  it("auto-matches the certain lines and leaves the rest for a person", async () => {
    const port = new MockBillingAdapter();
    const board = await port.bank();
    expect(board.summary).toMatchObject({ matched: 4, unmatched: 2 });
    const fee = board.items.find((row) => row.description === "MONTHLY ACCOUNT FEE");
    expect(fee?.reason).toBe("No open record has exactly this amount.");
    await expect(port.ignoreBank(fee?.id ?? "", "")).rejects.toThrow("Say why");
    const ignored = await port.ignoreBank(fee?.id ?? "", "Bank fee");
    expect(ignored.summary.ignored).toBe(1);
  });

  it("imports, skips repeats, and a manual match can be undone", async () => {
    const port = new MockBillingAdapter();
    const text = "2031-03-01, Mystery deposit, 913.37\nbad";
    const first = await port.importBank(text);
    expect(first.result).toMatchObject({ added: 1, matched: 0 });
    expect(first.result?.skipped).toHaveLength(1);
    expect((await port.importBank(text)).result).toMatchObject({ added: 0, duplicates: 1 });
    const unmatched = first.items.find((row) => row.description === "Mystery deposit");
    const option = unmatched?.options[0];
    expect(option).toBeDefined();
    const done = await port.matchBank(unmatched?.id ?? "", option?.kind ?? "invoice", option?.id ?? "");
    expect(done.items.find((row) => row.id === unmatched?.id)).toMatchObject({ status: "matched", byPerson: true });
    await expect(port.matchBank(unmatched?.id ?? "", option?.kind ?? "invoice", option?.id ?? "")).rejects.toThrow("already matched");
    const back = await port.unmatchBank(unmatched?.id ?? "");
    expect(back.items.find((row) => row.id === unmatched?.id)?.status).toBe("unmatched");
  });

  it("refuses money out against a customer invoice", async () => {
    const port = new MockBillingAdapter();
    const out = (await port.importBank("2031-03-01, Mystery payment, -55.55")).items.find((row) => row.description === "Mystery payment");
    const invoices = await port.receivables();
    await expect(port.matchBank(out?.id ?? "", "invoice", invoices[0].id)).rejects.toThrow("Money in matches");
  });

  it("keeps early-pay terms on a supplier invoice and rejects nonsense", async () => {
    const port = new MockBillingAdapter();
    const made = await port.capture({ text: "From: Acme\nInvoice # A-100\nTotal: $500.00\n2/10 net 30" });
    expect(made.invoice).toMatchObject({ discountPct: 2, discountDays: 10 });
    await expect(port.updatePayable(made.invoice.id, { discountPct: 70, discountDays: 5 })).rejects.toThrow("between 0 and 50");
    const cleared = await port.updatePayable(made.invoice.id, { discountPct: 0 });
    expect(cleared.invoice).toMatchObject({ discountPct: 0, discountDays: 0 });
  });
});

describe("tax preparation", () => {
  const costs = costRecords(
    [expense(), expense({ id: "e2", vendor: "Small Shop", amount: 120, category: "Office" })],
    [bill({ receivedOn: "2031-02-10", discountPct: 0, amount: 300 })],
  ).costs;
  const tax = taxYear(
    "2031",
    [
      invoice(),
      invoice({ id: "i2", state: "partially_paid", paidOn: null, paid: 400, total: 900 }),
      invoice({ id: "i3", paidOn: "2030-12-30" }),
    ],
    costs,
  );

  it("counts fully paid invoices in the year and notes partial payments", () => {
    expect(tax.revenue).toBe(1000);
    expect(tax.partial).toBe(400);
    expect(tax.costs).toBe(1120);
    expect(tax.profit).toBe(-120);
  });

  it("lists vendors at or over the watch level and keeps the records behind each", () => {
    expect(tax.vendors.filter((row) => row.over).map((row) => row.vendor)).toEqual(["Ridgeline"]);
    expect(tax.categories[0]).toMatchObject({ category: "Materials", total: 1000 });
    expect(tax.categories[0].refs).toHaveLength(2);
  });

  it("assumes no rate and never sets aside from a loss", () => {
    expect(setAside(5000, null)).toBeNull();
    expect(setAside(5000, 25)).toBe(1250);
    expect(setAside(-100, 25)).toBe(0);
    expect(setAside(5000, 90)).toBeNull();
  });

  it("exports a CSV with the basis stated", () => {
    const csv = taxCsv(tax);
    expect(csv).toContain('"Revenue","Collected on paid invoices","1000"');
    expect(csv).toContain("Confirm with your accountant");
  });
});
