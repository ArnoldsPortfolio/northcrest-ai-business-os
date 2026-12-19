import { type Pool, options as bankOptions, decide, parseStatement } from "../bank";
import {
  OPEN_CUSTOMER,
  type PaidEvent,
  type RawInvoice,
  type RawPayable,
  addDays,
  buildCards,
  buildCash,
  buildFocus,
  buildReview,
  cents,
  gatingFlags,
  missingCustomerFields,
  nextRun,
  payableRow,
  receivableNextAction,
  receivableRow,
  receivableState,
} from "../engine";
import { CATEGORIES, OWNER_ONLY_OVER, readReceipt } from "../finance";
import type { BillingPort } from "../ports";
import type {
  AuditItem,
  AutomationSettings,
  Automations,
  BankBoard,
  BankKind,
  BankLine,
  BankResult,
  Budget,
  CaptureInput,
  ComplianceInput,
  ComplianceItem,
  Contact,
  ExpenseBoard,
  ExpenseDetail,
  ExpenseEdit,
  ExpenseInput,
  ExpenseResult,
  InvoiceEvent,
  MatchOption,
  NewInvoiceInput,
  PayableDetail,
  PayableResult,
  Payment,
  Person,
  ReceivableDetail,
  ReceivableResult,
  Recurring,
  RunResult,
  SpendRecord,
} from "../types";

const OWNER = "Jordan Hale";
const todayIso = () => new Date().toISOString().slice(0, 10);

export const DEFAULT_SETTINGS: AutomationSettings = {
  reminders: { on: true, beforeDays: [3], afterDays: [3, 7, 14] },
  recurring: { on: true },
  capture: { on: true },
  routing: { on: true, approverUserId: "u-owner", largeAmount: 5000, largeApproverUserId: null },
  matching: { on: true },
  flagging: { on: true },
  reconcile: { on: false },
};

const LABELS: Record<string, [string, string]> = {
  reminders: ["Customer reminders", "Remind customers before and after the due date. Stops the moment a payment is recorded."],
  recurring: ["Recurring invoices", "Create invoices on the schedules you set up. New ones start as drafts for you to send."],
  capture: ["Supplier invoice capture", "Read the supplier, number, total, due date and PO from pasted or uploaded invoice text."],
  routing: ["Approval routing", "Send supplier invoices to the right approver. Large ones go to a second person."],
  matching: ["Purchase order matching", "Match supplier invoices to a purchase order or expense when the PO number is exact."],
  flagging: [
    "Duplicate and mismatch flags",
    "Flag duplicates, totals that do not match, and missing fields. These always wait for a person.",
  ],
  reconcile: [
    "Payment reconciliation",
    "Apply an incoming payment when exactly one open invoice has that balance. Anything less certain goes to review.",
  ],
};

const PEOPLE: Person[] = [
  { id: "u-owner", fullName: OWNER, role: "owner" },
  { id: "u-dispatch", fullName: "Casey Nguyen", role: "dispatcher" },
];

const CONTACTS: Contact[] = [
  { id: "c-dana", fullName: "Dana Whitfield", email: "dana.whitfield@example.com" },
  { id: "c-elena", fullName: "Elena Marsh", email: "elena.marsh@example.com" },
  { id: "c-greg", fullName: "Greg Lindqvist", email: "greg.lindqvist@example.com" },
  { id: "c-parker", fullName: "Parker Singh", email: "parker.singh@example.com" },
];

function fail(message: string): never {
  throw new Error(message);
}

export class MockBillingAdapter implements BillingPort {
  private seq = 100;
  private invoices: RawInvoice[] = [];
  private bills: RawPayable[] = [];
  private spend: SpendRecord[] = [];
  private payments: (Payment & { invoiceId: string | null })[] = [];
  private events = new Map<string, InvoiceEvent[]>();
  private recurringList: Recurring[] = [];
  private expenseList: ExpenseDetail[] = [];
  private budgetList: Budget[] = [];
  private complianceList: ComplianceItem[] = [];
  private bankList: (BankLine & { byId: string | null })[] = [];
  private settings: AutomationSettings = structuredClone(DEFAULT_SETTINGS);
  private lastRun: RunResult | null = null;
  private seeded = false;

  private today = () => todayIso();

  private seed() {
    if (this.seeded) return;
    this.seeded = true;
    const t = this.today();
    const inv = (
      n: number,
      contact: Contact,
      title: string,
      status: RawInvoice["status"],
      total: number,
      balance: number,
      due: number | null,
      extra: Partial<RawInvoice> = {},
    ) => {
      this.invoices.push({
        id: `inv-${n}`,
        number: `INV-${1100 + n}`,
        title,
        contactId: contact.id,
        customer: contact.fullName,
        email: contact.email,
        status,
        total,
        balance,
        dueOn: due === null ? null : addDays(t, due),
        viewed: false,
        owner: OWNER,
        disputeReason: null,
        remindersOn: true,
        lastReminderAt: null,
        payLink: null,
        sentAt: status === "draft" ? null : addDays(t, -10),
        failedPayments: 0,
        issuedOn: addDays(t, -10),
        ...extra,
      });
    };
    inv(1, CONTACTS[0], "Furnace tune-up, two units", "sent", 640, 640, -9, { viewed: true });
    inv(2, CONTACTS[1], "Mini-split install", "partially_paid", 4200, 2700, 5);
    inv(3, CONTACTS[2], "Water heater flush", "sent", 185, 185, 3, { failedPayments: 1 });
    inv(4, CONTACTS[0], "Emergency call-out", "disputed", 350, 350, -2, {
      disputeReason: "The customer says the visit was under an hour.",
    });
    inv(5, CONTACTS[1], "Duct cleaning", "sent", 380, 380, null);
    inv(6, CONTACTS[2], "Spring AC check", "draft", 129, 129, 14);
    inv(7, CONTACTS[3], "AC repair", "sent", 420, 420, 14);
    this.payments.push({
      id: "pay-1",
      invoiceId: "inv-2",
      amount: 1500,
      status: "succeeded",
      kind: "deposit",
      method: "card",
      note: "",
      receivedOn: addDays(t, -6),
      createdAt: addDays(t, -6),
    });
    this.payments.push({
      id: "pay-2",
      invoiceId: null,
      amount: 640,
      status: "succeeded",
      kind: "payment",
      method: "bank",
      note: "Bank line",
      receivedOn: addDays(t, -1),
      createdAt: addDays(t, -1),
    });
    const po = (id: string, kind: SpendRecord["kind"], supplier: string, number: string, amount: number) =>
      this.spend.push({ id, kind, supplierName: supplier, number, amount, spentOn: addDays(t, -14) });
    po("sp-1", "purchase_order", "Cascade Supply Co.", "PO-2041", 1284.5);
    po("sp-2", "purchase_order", "Northwind Fuel & Fleet", "PO-2050", 412);
    po("sp-3", "expense", "Redline Parts Wholesale", "EXP-118", 742.1);
    const pay = (
      n: number,
      supplier: string,
      number: string,
      amount: number,
      due: number | null,
      status: RawPayable["status"],
      extra: Partial<RawPayable> = {},
    ) =>
      this.bills.push({
        id: `sup-${n}`,
        seq: n,
        supplier,
        number,
        amount,
        dueOn: due === null ? null : addDays(t, due),
        receivedOn: addDays(t, -3),
        status,
        source: "upload",
        approver: OWNER,
        approvedAt: null,
        scheduledFor: null,
        paidOn: null,
        poNumber: "",
        spendId: null,
        blockReason: "",
        cleared: [],
        ...extra,
      });
    pay(1, "Cascade Supply Co.", "INV-8841", 1284.5, 4, "awaiting_approval", { poNumber: "PO-2041", spendId: "sp-1" });
    pay(2, "Cascade Supply Co.", "INV-8855", 2310, 20, "scheduled", { approvedAt: t, scheduledFor: addDays(t, 20) });
    pay(3, "Redline Parts Wholesale", "RP-5521", 742.1, -3, "awaiting_approval");
    pay(4, "Redline Parts Wholesale", "RP-5521", 742.1, -3, "received");
    pay(5, "Northwind Fuel & Fleet", "NF-3310", 389, 6, "awaiting_approval", { poNumber: "PO-2050", spendId: "sp-2" });
    pay(6, "Cascade Supply Co.", "INV-8860", 150, 9, "blocked", { blockReason: "Wrong ship-to address. Waiting on a credit memo." });
    pay(7, "Northwind Fuel & Fleet", "NF-3301", 356, -6, "paid", { approvedAt: t, paidOn: addDays(t, -5) });
    pay(8, "Harbor Tool Rental", "", 220, null, "received", { source: "email" });
    const past = (n: number, contact: Contact, title: string, total: number, ago: number, late: number) => {
      const due = addDays(t, -ago + 14);
      this.invoices.push({
        id: `inv-${n}`,
        number: `INV-${1000 + n}`,
        title,
        contactId: contact.id,
        customer: contact.fullName,
        email: contact.email,
        status: "paid",
        total,
        balance: 0,
        dueOn: due,
        viewed: true,
        owner: OWNER,
        disputeReason: null,
        remindersOn: false,
        lastReminderAt: null,
        payLink: null,
        sentAt: addDays(t, -ago),
        failedPayments: 0,
        issuedOn: addDays(t, -ago),
        paidOn: addDays(due, late),
      });
    };
    past(81, CONTACTS[0], "Boiler service", 980, 88, 22);
    past(89, CONTACTS[0], "Thermostat swap", 540, 61, 17);
    past(92, CONTACTS[1], "Filter plan, annual", 620, 75, -1);
    past(95, CONTACTS[1], "Duct repair", 1450, 49, 2);
    past(97, CONTACTS[2], "Drain clearing", 260, 38, 6);
    past(99, CONTACTS[2], "Water softener", 780, 24, 4);
    const history = (n: number, supplier: string, number: string, amount: number, received: number, paidDay: number) =>
      this.bills.push({
        id: `sup-${n}`,
        seq: n,
        supplier,
        number,
        amount,
        dueOn: addDays(t, paidDay),
        receivedOn: addDays(t, received),
        status: "paid",
        source: "upload",
        approver: OWNER,
        approvedAt: addDays(t, received),
        scheduledFor: null,
        paidOn: addDays(t, paidDay),
        poNumber: "",
        spendId: null,
        blockReason: "",
        cleared: [],
      });
    history(9, "Redline Parts Wholesale", "RP-5190", 298, -88, -72);
    history(10, "Redline Parts Wholesale", "RP-5302", 315.4, -58, -43);
    history(11, "Cascade Supply Co.", "INV-8702", 1190, -75, -50);
    history(12, "Northwind Fuel & Fleet", "NF-3188", 342, -50, -30);
    const groups: Record<string, string> = {
      "Cascade Supply Co.": "Materials",
      "Redline Parts Wholesale": "Materials",
      "Northwind Fuel & Fleet": "Fuel & vehicles",
      "Harbor Tool Rental": "Tools & equipment",
    };
    for (const bill of this.bills) bill.category = groups[bill.supplier] ?? "Other";
    const exp = (
      n: number,
      vendor: string,
      description: string,
      amount: number,
      category: string,
      ago: number,
      status: ExpenseDetail["status"],
      job: string | null,
    ) => {
      const inv = job ? this.invoices.find((item) => item.number === job) : undefined;
      this.expenseList.push({
        id: `exp-${n}`,
        spentOn: addDays(t, -ago),
        vendor,
        description,
        amount,
        category,
        status,
        source: "manual",
        contactId: inv?.contactId ?? null,
        contactName: inv?.customer ?? "",
        invoiceId: inv?.id ?? null,
        invoiceNumber: inv?.number ?? "",
        submittedBy: OWNER,
        decidedBy: status === "approved" ? OWNER : "",
        decidedAt: status === "approved" ? t : null,
        rejectReason: "",
        ownerOnly: amount >= OWNER_ONLY_OVER,
        receiptText: "",
        events: [],
      });
    };
    exp(1, "Ridgeline Hardware", "Fittings and copper line", 186.4, "Materials", 4, "approved", "INV-1102");
    exp(2, "Ridgeline Hardware", "Furnace igniter and filters", 96.2, "Materials", 12, "approved", "INV-1101");
    exp(3, "Ridgeline Hardware", "Duct and sealant", 410.55, "Materials", 38, "approved", "INV-1095");
    exp(4, "Ridgeline Hardware", "Pipe and fittings", 380, "Materials", 68, "approved", "INV-1081");
    exp(5, "Summit Fuel Card", "Van fuel", 212.75, "Fuel & vehicles", 6, "approved", null);
    exp(6, "Summit Fuel Card", "Van fuel", 198.3, "Fuel & vehicles", 36, "approved", null);
    exp(7, "Summit Fuel Card", "Van fuel", 205.1, "Fuel & vehicles", 66, "approved", null);
    exp(8, "Pinecrest Software", "Scheduling software", 79, "Software", 9, "approved", null);
    exp(9, "Pinecrest Software", "Scheduling software", 79, "Software", 40, "approved", null);
    exp(10, "Pinecrest Software", "Scheduling software", 79, "Software", 70, "approved", null);
    exp(11, "Trailhead Tools", "Impact driver set", 640, "Tools & equipment", 2, "submitted", null);
    exp(12, "Mesa Marketing", "Yard signs", 150, "Marketing", 3, "submitted", null);
    this.budgetList = [
      { category: "Materials", monthlyAmount: 800, alertAtPct: 80 },
      { category: "Fuel & vehicles", monthlyAmount: 450, alertAtPct: 80 },
      { category: "Tools & equipment", monthlyAmount: 400, alertAtPct: 80 },
      { category: "Software", monthlyAmount: 100, alertAtPct: 90 },
      { category: "Marketing", monthlyAmount: 300, alertAtPct: 80 },
    ];
    const due = (n: number, title: string, kind: ComplianceItem["kind"], offset: number, note: string) =>
      this.complianceList.push({ id: `cmp-${n}`, title, kind, dueOn: addDays(t, offset), note, done: false, doneAt: null });
    due(1, "Sales tax filing", "tax", -3, "Placeholder date. Confirm the real date with your accountant.");
    due(2, "General liability insurance renewal", "insurance", 9, "Placeholder date. Check your policy.");
    due(3, "Quarterly estimated tax payment", "tax", 20, "Placeholder date. Confirm the amount and date with your accountant.");
    due(4, "Contractor license renewal", "license", 45, "Placeholder date. Check your license.");
    for (const [number, pct, days] of [
      ["INV-8855", 2, 10],
      ["NF-3310", 1, 10],
      ["INV-8841", 1.5, 15],
    ] as const) {
      const bill = this.bills.find((item) => item.number === number);
      if (bill) Object.assign(bill, { discountPct: pct, discountDays: days });
    }
    const only = "Exact amount, and the only open record with it.";
    const none = "No open record has exactly this amount.";
    const line = (n: number, ago: number, description: string, amount: number, kind: BankKind | null, number: string, reason: string) => {
      const pool = this.bankPool();
      const record = kind
        ? pool.find(
            (r) => r.kind === kind && (r.label.startsWith(number) || r.name === number) && r.cents === Math.round(Math.abs(amount) * 100),
          )
        : undefined;
      this.bankList.push({
        id: `bnk-${n}`,
        postedOn: addDays(t, -ago),
        description,
        amount,
        status: record ? "matched" : "unmatched",
        matchKind: record?.kind ?? null,
        matchId: record?.id ?? null,
        matchLabel: record?.label ?? "",
        reason,
        byPerson: false,
        options: [],
        byId: null,
      });
    };
    line(1, 3, "DEPOSIT ACH Dana Whitfield", 640, "invoice", "INV-1101", only);
    line(2, 3, "CHECK DEPOSIT 4471", 2700, "invoice", "INV-1102", only);
    line(3, 2, "ACH DEBIT Cascade Supply Co", -2310, "bill", "INV-8855", only);
    line(4, 2, "CARD Ridgeline Hardware", -96.2, "expense", "Ridgeline Hardware", only);
    line(5, 1, "ACH DEBIT Redline Parts", -742.1, null, "", none);
    line(6, 1, "MONTHLY ACCOUNT FEE", -45, null, "", none);
    this.log("inv-1", "Sent", "Invoice sent to the customer.");
    this.log("inv-1", "Reminder queued", "Three days after the due date.", true);
    this.log("sup-2", "Approved", `Scheduled for ${addDays(t, 20)}.`);
    this.log("sup-7", "Marked paid", "Paid by Jordan Hale.");
    this.recurringList.push({
      id: "rec-1",
      contactId: "c-dana",
      contactName: "Dana Whitfield",
      title: "Maintenance plan",
      amount: 59,
      cadence: "monthly",
      nextOn: addDays(t, 12),
      netDays: 14,
      active: true,
    });
  }

  private log(id: string, event: string, detail = "", automated = false) {
    const list = this.events.get(id) ?? [];
    list.unshift({ event, detail, automated, createdAt: new Date().toISOString(), actor: automated ? null : OWNER });
    this.events.set(id, list);
  }

  private inv(id: string): RawInvoice {
    this.seed();
    return this.invoices.find((item) => item.id === id) ?? fail("Invoice not found");
  }

  private sup(id: string): RawPayable {
    this.seed();
    return this.bills.find((item) => item.id === id) ?? fail("Supplier invoice not found");
  }

  private receivableDetail(id: string): ReceivableDetail {
    const inv = this.inv(id);
    return {
      ...receivableRow(inv, this.today()),
      contactEmail: inv.email,
      payments: this.payments.filter((p) => p.invoiceId === id).map(({ invoiceId: _ignored, ...rest }) => rest),
      events: this.events.get(id) ?? [],
    };
  }

  private payableDetail(id: string): PayableDetail {
    const inv = this.sup(id);
    const row = payableRow(inv, this.bills, this.spend, this.today());
    return {
      ...row,
      notes: "",
      events: this.events.get(id) ?? [],
      matchOptions: this.spend.filter((s) => s.supplierName.toLowerCase() === inv.supplier.toLowerCase()),
    };
  }

  private rResult = (id: string, message: string): ReceivableResult => ({ message, invoice: this.receivableDetail(id) });
  private pResult = (id: string, message: string): PayableResult => ({ message, invoice: this.payableDetail(id) });

  private receivableRows() {
    this.seed();
    return this.invoices.map((inv) => receivableRow(inv, this.today()));
  }

  private payableRows() {
    this.seed();
    return this.bills.map((inv) => payableRow(inv, this.bills, this.spend, this.today()));
  }

  private openOptions(): MatchOption[] {
    const t = this.today();
    return this.invoices
      .filter((inv) => OPEN_CUSTOMER.includes(receivableState(inv, t)))
      .map((inv) => ({ invoiceId: inv.id, customer: inv.customer, number: inv.number, balance: inv.balance }));
  }

  private unmatched() {
    return this.payments
      .filter((p) => !p.invoiceId && p.status === "succeeded")
      .map((p) => ({ id: p.id, amount: p.amount, receivedOn: p.receivedOn ?? this.today() }));
  }

  // reads ---------------------------------------------------------------------

  async dashboard() {
    const receivables = this.receivableRows();
    const payables = this.payableRows();
    const review = buildReview(receivables, payables, this.unmatched(), this.openOptions());
    const t = this.today();
    return {
      today: t,
      cards: buildCards(receivables, payables, review.length, t),
      focus: buildFocus(receivables, payables),
      reviewCount: review.length,
      cash: buildCash(receivables, payables, this.paidEvents(), t, 14),
    };
  }

  private paidEvents(): PaidEvent[] {
    const incoming = this.payments
      .filter((p) => p.invoiceId && p.status === "succeeded")
      .map((p) => ({ day: p.receivedOn ?? this.today(), amount: p.amount, direction: "in" as const }));
    const outgoing = this.bills
      .filter((p) => p.status === "paid" && p.paidOn)
      .map((p) => ({ day: p.paidOn as string, amount: p.amount, direction: "out" as const }));
    return [...incoming, ...outgoing];
  }

  async receivables() {
    return this.receivableRows();
  }
  async receivable(id: string) {
    return this.receivableDetail(id);
  }
  async payables() {
    return this.payableRows();
  }
  async payable(id: string) {
    return this.payableDetail(id);
  }
  async cash(days: number) {
    return buildCash(this.receivableRows(), this.payableRows(), this.paidEvents(), this.today(), Math.max(7, Math.min(days, 90)));
  }
  async review() {
    return buildReview(this.receivableRows(), this.payableRows(), this.unmatched(), this.openOptions());
  }
  async sources() {
    this.seed();
    return {
      contacts: CONTACTS,
      quotes: [{ id: "q-1", title: "Water heater replacement", totalAmount: 6800, contactId: "c-elena", contactName: "Elena Marsh" }],
      people: PEOPLE,
      recurring: this.recurringList,
    };
  }
  private exp(id: string): ExpenseDetail {
    this.seed();
    return this.expenseList.find((item) => item.id === id) ?? fail("Expense not found");
  }

  private expResult(id: string, message: string): ExpenseResult {
    const row = this.exp(id);
    return { message, expense: { ...row, events: this.events.get(id) ?? [] } };
  }

  async expenses(): Promise<ExpenseBoard> {
    this.seed();
    const items = [...this.expenseList]
      .sort((a, b) => b.spentOn.localeCompare(a.spentOn))
      .map(({ receiptText: _r, events: _e, ...rest }) => rest);
    return { items, categories: [...CATEGORIES], ownerOnlyOver: OWNER_ONLY_OVER };
  }

  async expense(id: string): Promise<ExpenseDetail> {
    return this.expResult(id, "").expense;
  }

  async createExpense(input: ExpenseInput): Promise<ExpenseResult> {
    this.seed();
    const found = input.text?.trim() ? readReceipt(input.text) : null;
    const vendor = (input.vendor ?? found?.vendor ?? "").trim();
    const amount = input.amount ?? (found?.amount || 0);
    if (!vendor) fail("A vendor is required");
    if (!(amount > 0)) fail("The total could not be read. Enter it by hand.");
    const spentOn = input.spentOn ?? found?.spentOn ?? this.today();
    if (spentOn > addDays(this.today(), 1)) fail("The date is in the future");
    const inv = input.invoiceId
      ? (this.invoices.find((item) => item.id === input.invoiceId) ?? fail("Choose a job from your invoices"))
      : null;
    this.seq += 1;
    const id = `exp-${this.seq}`;
    this.expenseList.push({
      id,
      spentOn,
      vendor,
      description: input.description?.trim() ?? "",
      amount,
      category: (CATEGORIES as readonly string[]).includes(input.category ?? "") ? (input.category as string) : "Other",
      status: "submitted",
      source: input.text?.trim() ? "receipt" : "manual",
      contactId: inv?.contactId ?? input.contactId ?? null,
      contactName: inv?.customer ?? CONTACTS.find((c) => c.id === input.contactId)?.fullName ?? "",
      invoiceId: inv?.id ?? null,
      invoiceNumber: inv?.number ?? "",
      submittedBy: OWNER,
      decidedBy: "",
      decidedAt: null,
      rejectReason: "",
      ownerOnly: amount >= OWNER_ONLY_OVER,
      receiptText: input.text ?? "",
      events: [],
    });
    this.log(id, "Submitted", input.text?.trim() ? "Read from the receipt text. Check the vendor, total and date." : "Entered by hand.");
    return this.expResult(id, "Expense submitted for approval");
  }

  async updateExpense(id: string, edit: ExpenseEdit): Promise<ExpenseResult> {
    const row = this.exp(id);
    if (row.status !== "submitted") fail("Only an expense that is waiting for approval can be edited");
    if (edit.vendor !== undefined) row.vendor = edit.vendor.trim() || fail("A vendor is required");
    if (edit.amount !== undefined) {
      row.amount = edit.amount > 0 ? edit.amount : fail("The total must be more than 0");
      row.ownerOnly = row.amount >= OWNER_ONLY_OVER;
    }
    if (edit.spentOn) row.spentOn = edit.spentOn;
    if (edit.description !== undefined) row.description = edit.description.trim();
    if (edit.category !== undefined) row.category = (CATEGORIES as readonly string[]).includes(edit.category) ? edit.category : "Other";
    if (edit.invoiceId !== undefined || edit.contactId !== undefined) {
      const inv = edit.invoiceId
        ? (this.invoices.find((item) => item.id === edit.invoiceId) ?? fail("Choose a job from your invoices"))
        : null;
      Object.assign(row, {
        invoiceId: inv?.id ?? null,
        invoiceNumber: inv?.number ?? "",
        contactId: inv?.contactId ?? edit.contactId ?? null,
        contactName: inv?.customer ?? CONTACTS.find((c) => c.id === edit.contactId)?.fullName ?? "",
      });
    }
    this.log(id, "Details updated", "Details changed.");
    return this.expResult(id, "Expense updated");
  }

  async approveExpense(id: string): Promise<ExpenseResult> {
    const row = this.exp(id);
    if (row.status !== "submitted") fail("This expense was already decided");
    Object.assign(row, { status: "approved", decidedBy: OWNER, decidedAt: this.today() });
    this.log(id, "Approved");
    return this.expResult(id, "Expense approved");
  }

  async rejectExpense(id: string, note: string): Promise<ExpenseResult> {
    const row = this.exp(id);
    if (row.status !== "submitted") fail("This expense was already decided");
    if (note.trim().length < 3) fail("A reason is required");
    Object.assign(row, { status: "rejected", decidedBy: OWNER, decidedAt: this.today(), rejectReason: note.trim() });
    this.log(id, "Rejected", note.trim());
    return this.expResult(id, "Expense rejected");
  }

  async budgets(): Promise<Budget[]> {
    this.seed();
    return structuredClone(this.budgetList);
  }

  async saveBudgets(items: Budget[]) {
    this.seed();
    for (const item of items) {
      if (!(CATEGORIES as readonly string[]).includes(item.category)) fail("Choose a category from the list");
      if (item.monthlyAmount < 0) fail("A budget must be between 0 and 10,000,000");
      if (item.alertAtPct < 50 || item.alertAtPct > 100) fail("The alert level must be between 50 and 100 percent");
    }
    const next = items.filter((item) => item.monthlyAmount > 0);
    for (const item of next) {
      const before = this.budgetList.find((entry) => entry.category === item.category);
      if (!before || before.monthlyAmount !== item.monthlyAmount || before.alertAtPct !== item.alertAtPct)
        this.log(`bud-${item.category}`, "Budget set", `${item.category}: ${item.monthlyAmount} a month, alert at ${item.alertAtPct}%.`);
    }
    for (const before of this.budgetList)
      if (!next.some((item) => item.category === before.category))
        this.log(`bud-${before.category}`, "Budget removed", `${before.category}.`);
    this.budgetList = structuredClone(next);
    return { message: "Budgets saved", items: structuredClone(this.budgetList) };
  }

  async compliance(): Promise<ComplianceItem[]> {
    this.seed();
    return [...this.complianceList].sort((a, b) => a.dueOn.localeCompare(b.dueOn));
  }

  async addCompliance(input: ComplianceInput) {
    this.seed();
    if (input.title.trim().length < 2) fail("A title is required");
    if (!/^\d{4}-\d{2}-\d{2}$/.test(input.dueOn)) fail("Due date must be a date");
    this.seq += 1;
    const id = `cmp-${this.seq}`;
    this.complianceList.push({
      id,
      title: input.title.trim(),
      kind: input.kind,
      dueOn: input.dueOn,
      note: input.note?.trim() ?? "",
      done: false,
      doneAt: null,
    });
    this.log(id, "Date added", `${input.title.trim()}, due ${input.dueOn}.`);
    return { message: "Date added", items: await this.compliance() };
  }

  async completeCompliance(id: string, done: boolean) {
    this.seed();
    const item = this.complianceList.find((entry) => entry.id === id) ?? fail("Reminder not found");
    Object.assign(item, { done, doneAt: done ? this.today() : null });
    this.log(id, done ? "Marked done" : "Reopened");
    return { message: done ? "Marked done" : "Reopened", items: await this.compliance() };
  }

  private bankPool(): Pool[] {
    const rows: Pool[] = [];
    for (const inv of this.invoices) {
      const open = inv.balance > 0 && !["draft", "disputed", "paid"].includes(inv.status);
      rows.push({
        kind: "invoice",
        id: inv.id,
        sign: 1,
        cents: Math.round(inv.balance * 100),
        on: inv.dueOn ?? inv.issuedOn ?? null,
        name: inv.customer,
        label: `${inv.number} · ${inv.customer}`,
        open,
      });
    }
    for (const bill of this.bills) {
      const on = bill.paidOn ?? bill.scheduledFor ?? bill.dueOn;
      rows.push({
        kind: "bill",
        id: bill.id,
        sign: -1,
        cents: Math.round(bill.amount * 100),
        on,
        name: bill.supplier,
        label: `${bill.number || "Bill"} · ${bill.supplier || "Supplier"}`,
        open: ["scheduled", "paid"].includes(bill.status),
      });
    }
    for (const item of this.expenseList) {
      rows.push({
        kind: "expense",
        id: item.id,
        sign: -1,
        cents: Math.round(item.amount * 100),
        on: item.spentOn,
        name: item.vendor,
        label: `Expense · ${item.vendor}`,
        open: item.status === "approved",
      });
    }
    return rows;
  }

  private bankTaken() {
    return this.bankList.filter((row) => row.status === "matched").map((row) => ({ kind: row.matchKind, id: row.matchId }));
  }

  private bankBoard(): BankBoard {
    const pool = this.bankPool();
    const taken = this.bankTaken();
    const labels = new Map(pool.map((r) => [`${r.kind}:${r.id}`, r.label]));
    const items = [...this.bankList]
      .sort((a, b) => b.postedOn.localeCompare(a.postedOn))
      .map(({ byId: _by, ...row }) => ({
        ...row,
        matchLabel: row.matchId ? (labels.get(`${row.matchKind}:${row.matchId}`) ?? "A record that is no longer listed") : "",
        options:
          row.status === "unmatched"
            ? bankOptions(row, pool, taken).map((r) => ({ kind: r.kind, id: r.id, label: r.label, amount: r.cents / 100 }))
            : [],
      }));
    const waiting = items.filter((row) => row.status === "unmatched");
    const total = (list: BankLine[]) => Math.round(list.reduce((sum, row) => sum + Math.abs(row.amount), 0) * 100) / 100;
    return {
      items,
      summary: {
        matched: items.filter((row) => row.status === "matched").length,
        unmatched: waiting.length,
        ignored: items.filter((row) => row.status === "ignored").length,
        unmatchedIn: total(waiting.filter((row) => row.amount > 0)),
        unmatchedOut: total(waiting.filter((row) => row.amount < 0)),
      },
    };
  }

  private bankLine(id: string) {
    return this.bankList.find((row) => row.id === id) ?? fail("Bank line not found");
  }

  async bank(): Promise<BankBoard> {
    this.seed();
    return this.bankBoard();
  }

  async importBank(text: string): Promise<BankResult> {
    this.seed();
    const { lines, skipped } = parseStatement(text);
    if (lines.length === 0)
      fail("No lines could be read. Each line needs a date, a description and an amount, like 2026-12-10, ACH Cascade Supply, -640.00");
    const pool = this.bankPool();
    let added = 0;
    let matched = 0;
    let duplicates = 0;
    for (const line of lines) {
      if (
        this.bankList.some(
          (row) =>
            row.postedOn === line.postedOn &&
            row.description.toLowerCase() === line.description.toLowerCase() &&
            row.amount === line.amount,
        )
      ) {
        duplicates += 1;
        continue;
      }
      const result = decide(line, pool, this.bankTaken());
      this.seq += 1;
      const id = `bnk-${this.seq}`;
      this.bankList.push({
        id,
        ...line,
        status: result.record ? "matched" : "unmatched",
        matchKind: result.record?.kind ?? null,
        matchId: result.record?.id ?? null,
        matchLabel: "",
        reason: result.reason,
        byPerson: false,
        options: [],
        byId: null,
      });
      added += 1;
      if (result.record) matched += 1;
    }
    if (added)
      this.log(
        this.bankList[this.bankList.length - 1].id,
        "Statement imported",
        `${added} lines read, ${matched} matched automatically, ${added - matched} need review.`,
      );
    return { message: `${added} lines added, ${matched} matched`, result: { added, matched, duplicates, skipped }, ...this.bankBoard() };
  }

  async matchBank(id: string, kind: BankKind, recordId: string): Promise<BankResult> {
    const line = this.bankLine(id);
    if (line.status === "matched") fail("This line is already matched. Unmatch it first");
    const record = this.bankPool().find((r) => r.kind === kind && r.id === recordId) ?? fail("That record was not found");
    if (record.sign !== (line.amount > 0 ? 1 : -1))
      fail("Money in matches a customer invoice. Money out matches a supplier invoice or an expense");
    if (this.bankList.some((row) => row.status === "matched" && row.matchKind === kind && row.matchId === recordId))
      fail("Another bank line is already matched to that record");
    const gap = Math.abs(record.cents - Math.round(Math.abs(line.amount) * 100)) / 100;
    const reason = gap === 0 ? "Matched by a person." : `Matched by a person. The amounts differ by $${gap.toFixed(2)}.`;
    Object.assign(line, { status: "matched", matchKind: kind, matchId: recordId, reason, byPerson: true });
    this.log(id, "Matched", `${record.label}. ${reason}`);
    return { message: "Matched. This links the line to the record as evidence; it does not mark anything paid", ...this.bankBoard() };
  }

  async unmatchBank(id: string): Promise<BankResult> {
    const line = this.bankLine(id);
    if (line.status === "unmatched") fail("This line is not matched");
    Object.assign(line, { status: "unmatched", matchKind: null, matchId: null, reason: "Unmatched by a person.", byPerson: false });
    this.log(id, "Unmatched", line.description);
    return { message: "Unmatched", ...this.bankBoard() };
  }

  async ignoreBank(id: string, note: string): Promise<BankResult> {
    const line = this.bankLine(id);
    if (line.status === "matched") fail("Unmatch this line before you ignore it");
    if (note.trim().length < 3) fail("Say why this line is ignored, for example: bank fee or transfer between my accounts");
    Object.assign(line, { status: "ignored", reason: note.trim() });
    this.log(id, "Ignored", note.trim());
    return { message: "Ignored", ...this.bankBoard() };
  }

  async audit(): Promise<AuditItem[]> {
    this.seed();
    const items: AuditItem[] = [];
    for (const [id, list] of this.events) {
      const inv = this.invoices.find((item) => item.id === id);
      const bill = this.bills.find((item) => item.id === id);
      const expense = this.expenseList.find((item) => item.id === id);
      const item = this.complianceList.find((entry) => entry.id === id);
      const line = this.bankList.find((entry) => entry.id === id);
      const kind: AuditItem["kind"] | null = inv
        ? "customer"
        : bill
          ? "supplier"
          : expense
            ? "expense"
            : id.startsWith("bud-")
              ? "budget"
              : item
                ? "compliance"
                : line
                  ? "bank"
                  : null;
      if (!kind) continue;
      const who = inv?.customer ?? bill?.supplier ?? expense?.vendor ?? item?.title ?? line?.description ?? id.replace("bud-", "");
      for (const event of list) items.push({ ...event, kind, subjectId: id, number: inv?.number ?? bill?.number ?? "", who });
    }
    return items.sort((a, b) => b.createdAt.localeCompare(a.createdAt)).slice(0, 100);
  }

  async automations(): Promise<Automations> {
    this.seed();
    const t = this.today();
    const status: Record<string, string> = {
      reminders: `${this.dueReminders(t).length} reminder(s) due today`,
      recurring: `${this.recurringList.filter((r) => r.active).length} active schedule(s)`,
      capture: "On: paste or upload supplier invoice text on the Supplier tab",
      routing: `${this.bills.filter((p) => p.status === "awaiting_approval").length} waiting for approval`,
      matching: `${this.bills.filter((p) => p.spendId).length} matched, ${this.bills.filter((p) => !p.spendId && p.status !== "paid").length} unmatched`,
      flagging: `${this.payableRows().filter((p) => p.flags.length).length} supplier invoice(s) flagged`,
      reconcile: `${this.unmatched().length} payment(s) waiting for a match`,
    };
    return {
      settings: structuredClone(this.settings),
      people: PEOPLE,
      lastRun: this.lastRun,
      items: (Object.keys(LABELS) as (keyof AutomationSettings)[]).map((key) => ({
        key,
        label: LABELS[key][0],
        description: LABELS[key][1],
        on: this.settings[key].on,
        status: this.settings[key].on ? status[key] : "Off",
      })),
    };
  }

  // customer invoices ----------------------------------------------------------

  async createInvoice(input: NewInvoiceInput) {
    this.seed();
    const quote = input.quoteId ? { title: "Water heater replacement", amount: 6800, contact: CONTACTS[1] } : null;
    const contact = quote?.contact ?? CONTACTS.find((c) => c.id === input.contactId) ?? fail("Choose a customer");
    const title = quote?.title ?? (input.title?.trim() || fail("A description is required"));
    const amount = quote?.amount ?? (input.amount && input.amount > 0 ? input.amount : fail("Amount must be more than 0"));
    this.seq += 1;
    const id = `inv-${this.seq}`;
    this.invoices.push({
      id,
      number: `INV-${1100 + this.seq}`,
      title,
      contactId: contact.id,
      customer: contact.fullName,
      email: contact.email,
      status: "draft",
      total: amount,
      balance: amount,
      dueOn: addDays(this.today(), input.netDays),
      viewed: false,
      owner: OWNER,
      disputeReason: null,
      remindersOn: true,
      lastReminderAt: null,
      payLink: null,
      sentAt: null,
      failedPayments: 0,
      issuedOn: this.today(),
    });
    this.log(id, "Created", quote ? "Draft created from an estimate." : "Draft created.");
    if (input.sendNow) return this.sendInvoice(id, input.onlinePayment);
    return this.rResult(id, "Draft invoice created");
  }

  async updateInvoice(id: string, edit: { dueOn?: string; contactId?: string; title?: string; amount?: number }) {
    const inv = this.inv(id);
    if (receivableState(inv, this.today()) === "paid") fail("A paid invoice cannot be edited");
    if (edit.dueOn) inv.dueOn = edit.dueOn;
    if (edit.title !== undefined) inv.title = edit.title;
    if (edit.contactId) {
      const contact = CONTACTS.find((c) => c.id === edit.contactId) ?? fail("Customer not found");
      Object.assign(inv, { contactId: contact.id, customer: contact.fullName, email: contact.email });
    }
    if (edit.amount !== undefined) {
      const paid = inv.total - inv.balance;
      if (edit.amount < paid) fail("The total cannot be less than what is already paid");
      Object.assign(inv, { total: edit.amount, balance: cents(edit.amount - paid) });
    }
    this.log(id, "Details updated");
    return this.rResult(id, "Invoice updated");
  }

  async sendInvoice(id: string, onlinePayment: boolean) {
    const inv = this.inv(id);
    if (receivableState(inv, this.today()) !== "draft") fail("Only a draft can be sent. Use a reminder for an invoice already sent.");
    const missing = missingCustomerFields(inv);
    if (missing.length) fail(`Add ${missing.join(", ")} before sending.`);
    Object.assign(inv, {
      status: "sent",
      sentAt: new Date().toISOString(),
      payLink: onlinePayment ? `https://pay.example.com/i/${id}` : null,
      remindersOn: true,
    });
    this.log(id, "Sent", onlinePayment ? "Sent with an online payment link." : "Sent without an online payment link.");
    return this.rResult(id, `Sent ${inv.number} to ${inv.customer}`);
  }

  async remind(id: string) {
    return this.rResult(id, this.queueReminder(this.inv(id), false));
  }

  private queueReminder(inv: RawInvoice, automated: boolean): string {
    const state = receivableState(inv, this.today());
    if (state === "disputed") fail("This invoice is disputed. Resolve the dispute before sending a reminder.");
    if (state === "draft") fail("Send the invoice first.");
    if (state === "paid") fail("This invoice is already paid.");
    if (!inv.email) fail("The customer has no email address. Add one on the customer record.");
    inv.lastReminderAt = new Date().toISOString();
    this.log(inv.id, "Reminder queued", `Reminder for ${inv.email}.`, automated);
    return `Reminder queued for ${inv.customer}`;
  }

  async recordPayment(id: string, input: { amount: number; kind: string; method: string; receivedOn?: string; note?: string }) {
    const inv = this.inv(id);
    if (!(input.amount > 0)) fail("Amount must be more than 0");
    const message = this.applyAmount(
      inv,
      input.amount,
      `${input.kind[0].toUpperCase()}${input.kind.slice(1)} of $${input.amount.toFixed(2)} by ${input.method}`,
    );
    this.payments.unshift({
      id: `pay-${++this.seq}`,
      invoiceId: id,
      amount: input.amount,
      status: "succeeded",
      kind: input.kind,
      method: input.method,
      note: input.note ?? "",
      receivedOn: input.receivedOn ?? this.today(),
      createdAt: new Date().toISOString(),
    });
    return this.rResult(id, message);
  }

  private applyAmount(inv: RawInvoice, amount: number, label: string, automated = false): string {
    const state = receivableState(inv, this.today());
    if (state === "paid") fail("This invoice is already paid");
    if (amount > inv.balance + 0.009) fail(`That is more than the $${inv.balance.toFixed(2)} still owed`);
    const left = cents(inv.balance - amount);
    if (state === "disputed" && left <= 0) fail("Resolve the dispute before recording the final payment.");
    inv.balance = left;
    if (left <= 0) Object.assign(inv, { status: "paid", remindersOn: false, paidOn: this.today() });
    else if (state !== "draft" && state !== "disputed") inv.status = "partially_paid";
    const suffix = left <= 0 ? " Paid in full. Reminders stopped." : ` $${left.toFixed(2)} still owed.`;
    this.log(inv.id, "Payment recorded", `${label}.${suffix}`, automated);
    return `Recorded $${amount.toFixed(2)}.${suffix}`;
  }

  async dispute(id: string, reason: string) {
    const inv = this.inv(id);
    const state = receivableState(inv, this.today());
    if (state === "draft" || state === "paid") fail("Only a sent invoice can be disputed");
    if (reason.trim().length < 3) fail("A reason is required");
    Object.assign(inv, { status: "disputed", disputeReason: reason.trim() });
    this.log(id, "Disputed", reason.trim());
    return this.rResult(id, "Marked as disputed. Reminders are paused.");
  }

  async resolveDispute(id: string, input: { outcome: "keep" | "credit"; creditAmount?: number; note: string }) {
    const inv = this.inv(id);
    if (receivableState(inv, this.today()) !== "disputed") fail("This invoice is not disputed");
    if (input.note.trim().length < 3) fail("A resolution note is required");
    if (input.outcome === "credit") {
      const credit = input.creditAmount ?? 0;
      if (!(credit > 0)) fail("Credit must be more than 0");
      if (credit > inv.balance + 0.009) fail(`The credit cannot be more than the $${inv.balance.toFixed(2)} still owed`);
      inv.total = cents(inv.total - credit);
      inv.balance = cents(inv.balance - credit);
      Object.assign(inv, {
        status: inv.balance <= 0 ? "paid" : "sent",
        disputeReason: null,
        remindersOn: inv.balance > 0,
        ...(inv.balance <= 0 ? { paidOn: this.today() } : {}),
      });
      this.log(id, "Dispute resolved", `Credit of $${credit.toFixed(2)} given. ${input.note}`);
      return this.rResult(id, `Dispute resolved with a $${credit.toFixed(2)} credit.`);
    }
    Object.assign(inv, { status: "sent", disputeReason: null });
    this.log(id, "Dispute resolved", `Invoice stands. ${input.note}`);
    return this.rResult(id, "Dispute resolved. The invoice stands.");
  }

  async setReminders(id: string, on: boolean) {
    this.inv(id).remindersOn = on;
    this.log(id, `Reminders ${on ? "on" : "off"}`);
    return this.rResult(id, on ? "Reminders on" : "Reminders off");
  }

  async reconcile(paymentId: string, invoiceId: string) {
    const pay = this.payments.find((p) => p.id === paymentId && !p.invoiceId) ?? fail("That payment is already matched or missing");
    const message = this.applyAmount(this.inv(invoiceId), pay.amount, "Payment matched from the bank feed");
    pay.invoiceId = invoiceId;
    return this.rResult(invoiceId, message);
  }

  // supplier invoices ----------------------------------------------------------

  async capture(input: CaptureInput) {
    this.seed();
    const read =
      input.text?.trim() && this.settings.capture.on
        ? readText(input.text)
        : { supplier: "", number: "", amount: 0, dueOn: null as string | null, po: "", discountPct: 0, discountDays: 0 };
    const supplier = (input.supplierName || read.supplier || "").trim();
    const number = (input.number || read.number || "").trim();
    const amount = input.amount || read.amount || 0;
    if (!supplier && !number && !amount) fail("Nothing could be read. Paste the invoice text or fill in the supplier, number and total.");
    this.seq += 1;
    const id = `sup-${this.seq}`;
    this.bills.push({
      id,
      seq: this.seq,
      supplier,
      number,
      amount,
      dueOn: input.dueOn || read.dueOn,
      receivedOn: this.today(),
      status: "received",
      source: input.text?.trim() ? "upload" : "manual",
      approver: "",
      approvedAt: null,
      scheduledFor: null,
      paidOn: null,
      poNumber: (input.poNumber || read.po || "").trim(),
      spendId: null,
      blockReason: "",
      cleared: [],
      discountPct: input.discountPct ?? read.discountPct,
      discountDays: input.discountDays ?? read.discountDays,
    });
    this.log(id, "Received", input.text?.trim() ? "Details read from the invoice text." : "Entered by hand.");
    this.autoMatch(this.sup(id));
    if (this.settings.routing.on) this.route(this.sup(id), true);
    return this.pResult(id, "Supplier invoice added");
  }

  private autoMatch(inv: RawPayable): boolean {
    if (inv.spendId || !inv.poNumber || !this.settings.matching.on) return false;
    const found = this.spend.filter((s) => s.number === inv.poNumber);
    if (found.length !== 1) return false;
    inv.spendId = found[0].id;
    this.log(inv.id, "Matched", `Matched to ${inv.poNumber} (exact number).`, true);
    return true;
  }

  private route(inv: RawPayable, automated: boolean): string {
    if (inv.status !== "received") fail("This invoice was already sent for approval");
    const large = inv.amount >= this.settings.routing.largeAmount && this.settings.routing.largeAmount > 0;
    const id = (large ? this.settings.routing.largeApproverUserId : null) ?? this.settings.routing.approverUserId;
    const who = PEOPLE.find((p) => p.id === id)?.fullName ?? OWNER;
    Object.assign(inv, { status: "awaiting_approval", approver: who });
    this.log(inv.id, "Sent for approval", `Routed to ${who}.`, automated);
    return `Sent to ${who} for approval`;
  }

  private requireClear(inv: RawPayable, verb: string) {
    const flags = gatingFlags(inv, this.bills, this.spend);
    if (flags.length) fail(`Review the ${flags[0].label.toLowerCase()} before you ${verb}. ${flags[0].detail}`);
  }

  async updatePayable(
    id: string,
    edit: {
      supplierName?: string;
      number?: string;
      amount?: number;
      dueOn?: string;
      poNumber?: string;
      category?: string;
      discountPct?: number;
      discountDays?: number;
    },
  ) {
    const inv = this.sup(id);
    if (inv.status === "paid") fail("A paid invoice cannot be edited");
    if (edit.supplierName !== undefined) inv.supplier = edit.supplierName.trim();
    if (edit.number !== undefined) inv.number = edit.number.trim();
    if (edit.poNumber !== undefined) inv.poNumber = edit.poNumber.trim();
    if (edit.amount !== undefined) inv.amount = edit.amount;
    if (edit.dueOn) inv.dueOn = edit.dueOn;
    const detailsChanged = [edit.supplierName, edit.number, edit.poNumber, edit.amount, edit.dueOn].some(
      (value) => value !== undefined && value !== "",
    );
    if (detailsChanged) {
      inv.cleared = [];
      this.log(id, "Details updated", "Earlier review decisions were reset because the details changed.");
    }
    if (edit.category !== undefined && edit.category !== (inv.category ?? "Other")) {
      inv.category = (CATEGORIES as readonly string[]).includes(edit.category) ? edit.category : "Other";
      this.log(id, "Category set", `Counted as ${inv.category}.`);
    }
    if (edit.discountPct !== undefined || edit.discountDays !== undefined) {
      const pct = edit.discountPct ?? 0;
      const days = edit.discountDays ?? 0;
      if (pct < 0 || pct > 50 || (pct > 0 && (days < 1 || days > 120)))
        fail("The discount must be between 0 and 50 percent, paid within 1 to 120 days");
      Object.assign(inv, pct === 0 ? { discountPct: 0, discountDays: 0 } : { discountPct: pct, discountDays: days });
      this.log(id, "Early-pay terms set", pct === 0 ? "Early-pay terms removed." : `${pct}% if paid within ${days} days.`);
    }
    return this.pResult(id, "Supplier invoice updated");
  }

  async submit(id: string) {
    return this.pResult(id, this.route(this.sup(id), false));
  }

  async approve(id: string) {
    const inv = this.sup(id);
    if (inv.status !== "awaiting_approval")
      fail(inv.status === "received" ? "Send this invoice for approval first" : "This invoice is not waiting for approval");
    this.requireClear(inv, "approve it");
    const t = this.today();
    const when = inv.dueOn && inv.dueOn > t ? inv.dueOn : t;
    Object.assign(inv, { status: "scheduled", approvedAt: new Date().toISOString(), scheduledFor: when });
    this.log(id, "Approved", `Scheduled for ${when}.`);
    return this.pResult(id, `Approved. Payment scheduled for ${when}`);
  }

  async schedule(id: string, scheduledFor: string) {
    const inv = this.sup(id);
    if (!inv.approvedAt || inv.status === "paid" || inv.status === "blocked") fail("Only an approved, unpaid invoice can be scheduled");
    this.requireClear(inv, "schedule it");
    if (scheduledFor < this.today()) fail("Pick today or a later date");
    Object.assign(inv, { status: "scheduled", scheduledFor });
    this.log(id, "Scheduled", `Payment set for ${scheduledFor}.`);
    return this.pResult(id, `Payment scheduled for ${scheduledFor}`);
  }

  async markPaid(id: string, paidOn?: string) {
    const inv = this.sup(id);
    if (inv.status === "paid") fail("This invoice is already paid");
    if (inv.status === "blocked") fail("This invoice is blocked. Resolve the block first.");
    this.requireClear(inv, "mark it paid");
    Object.assign(inv, { status: "paid", paidOn: paidOn ?? this.today(), approvedAt: inv.approvedAt ?? new Date().toISOString() });
    this.log(id, "Paid", `Marked paid on ${inv.paidOn}.`);
    return this.pResult(id, "Marked as paid");
  }

  async block(id: string, reason: string) {
    const inv = this.sup(id);
    if (inv.status === "paid") fail("A paid invoice cannot be blocked");
    if (reason.trim().length < 3) fail("A reason is required");
    Object.assign(inv, { status: "blocked", blockReason: reason.trim() });
    this.log(id, "Blocked", reason.trim());
    return this.pResult(id, "Blocked. It will not be paid until you resolve it.");
  }

  async unblock(id: string, note: string) {
    const inv = this.sup(id);
    if (inv.status !== "blocked") fail("This invoice is not blocked");
    if (note.trim().length < 3) fail("A note is required");
    Object.assign(inv, { status: inv.approvedAt ? "scheduled" : "awaiting_approval", blockReason: "" });
    this.log(id, "Unblocked", note.trim());
    return this.pResult(id, "Block removed");
  }

  async match(id: string, spendRecordId: string | null) {
    const inv = this.sup(id);
    const chosen = spendRecordId
      ? (this.spend.find((s) => s.id === spendRecordId) ?? fail("That purchase order or expense was not found"))
      : null;
    inv.spendId = chosen?.id ?? null;
    inv.cleared = inv.cleared.filter((f) => f !== "mismatch");
    this.log(id, chosen ? "Matched" : "Match removed", chosen ? `Matched to ${chosen.number}.` : "");
    return this.pResult(id, chosen ? `Matched to ${chosen.number}` : "Match removed");
  }

  async reviewFlag(id: string, flag: "duplicate" | "mismatch", note: string) {
    const inv = this.sup(id);
    if (!gatingFlags(inv, this.bills, this.spend).some((f) => f.key === flag)) fail("That flag is not on this invoice");
    if (note.trim().length < 3) fail("A note explaining your decision is required");
    inv.cleared.push(flag);
    this.log(id, `Reviewed: ${flag}`, note.trim());
    return this.pResult(id, "Review recorded");
  }

  // recurring and automations -----------------------------------------------------

  async createRecurring(input: {
    contactId: string;
    title: string;
    amount: number;
    cadence: "weekly" | "monthly" | "quarterly";
    startOn: string;
    netDays: number;
  }) {
    this.seed();
    const contact = CONTACTS.find((c) => c.id === input.contactId) ?? fail("Choose a customer");
    if (!input.title.trim()) fail("A description is required");
    if (!(input.amount > 0)) fail("Amount must be more than 0");
    this.recurringList.push({
      id: `rec-${++this.seq}`,
      contactId: contact.id,
      contactName: contact.fullName,
      title: input.title.trim(),
      amount: input.amount,
      cadence: input.cadence,
      nextOn: input.startOn,
      netDays: input.netDays,
      active: true,
    });
    return { message: `Recurring invoice set up. Next one: ${input.startOn}`, recurring: this.recurringList };
  }

  async setRecurring(id: string, active: boolean) {
    const item = this.recurringList.find((r) => r.id === id) ?? fail("Recurring invoice not found");
    item.active = active;
    return { message: active ? "Resumed" : "Paused", recurring: this.recurringList };
  }

  async saveAutomations(patch: Record<string, unknown>) {
    this.seed();
    for (const key of Object.keys(this.settings) as (keyof AutomationSettings)[]) {
      const piece = patch[key];
      if (piece && typeof piece === "object") Object.assign(this.settings[key], piece);
    }
    return this.automations();
  }

  private dueReminders(t: string): RawInvoice[] {
    const cfg = this.settings.reminders;
    if (!cfg.on) return [];
    return this.invoices.filter((inv) => {
      const state = receivableState(inv, t);
      if (
        !["sent", "viewed", "partially_paid", "overdue"].includes(state) ||
        !inv.remindersOn ||
        !inv.dueOn ||
        !inv.email ||
        inv.balance <= 0
      )
        return false;
      if (inv.lastReminderAt?.slice(0, 10) === t) return false;
      const offset = Math.round((Date.parse(t) - Date.parse(inv.dueOn)) / 86_400_000);
      return cfg.afterDays.includes(offset) || (offset <= 0 && cfg.beforeDays.includes(-offset));
    });
  }

  async runAutomations() {
    this.seed();
    const t = this.today();
    const reminders = this.dueReminders(t).map((inv) => this.queueReminder(inv, true)).length;
    let created = 0;
    if (this.settings.recurring.on) {
      for (const item of this.recurringList.filter((r) => r.active)) {
        while (item.nextOn <= t && created < 12) {
          const contact = CONTACTS.find((c) => c.id === item.contactId) as Contact;
          this.seq += 1;
          this.invoices.push({
            id: `inv-${this.seq}`,
            number: `INV-${1100 + this.seq}`,
            title: item.title,
            contactId: contact.id,
            customer: contact.fullName,
            email: contact.email,
            status: "draft",
            total: item.amount,
            balance: item.amount,
            dueOn: addDays(item.nextOn, item.netDays),
            viewed: false,
            owner: OWNER,
            disputeReason: null,
            remindersOn: true,
            lastReminderAt: null,
            payLink: null,
            sentAt: null,
            failedPayments: 0,
          });
          this.log(`inv-${this.seq}`, "Created", `Draft created from the ${item.cadence} schedule.`, true);
          item.nextOn = nextRun(item.nextOn, item.cadence);
          created += 1;
        }
      }
    }
    const routed = this.settings.routing.on ? this.bills.filter((p) => p.status === "received").map((p) => this.route(p, true)).length : 0;
    const matched = this.bills.filter((p) => p.status !== "paid" && this.autoMatch(p)).length;
    let reconciled = 0;
    if (this.settings.reconcile.on) {
      for (const pay of this.unmatched()) {
        const options = this.openOptions().filter(
          (o) => receivableState(this.inv(o.invoiceId), t) !== "disputed" && cents(o.balance) === cents(pay.amount),
        );
        if (options.length === 1) {
          await this.reconcile(pay.id, options[0].invoiceId);
          reconciled += 1;
        }
      }
    }
    this.lastRun = { reminders, recurringCreated: created, routed, matched, reconciled, ranAt: new Date().toISOString() };
    const result = this.lastRun;
    const auto = await this.automations();
    return {
      ...auto,
      result,
      message: `Ran now: ${reminders} reminder(s) queued, ${created} recurring invoice(s) created, ${routed} routed for approval, ${matched} matched to a PO, ${reconciled} payment(s) reconciled`,
    };
  }
}

function readText(text: string) {
  const pick = (re: RegExp) => re.exec(text)?.[1]?.trim() ?? "";
  const amount = Number(
    pick(/(?:total\s*due|amount\s*due|balance\s*due|total)\s*[:-]?\s*\$?\s*([0-9][0-9,]*(?:\.[0-9]{2})?)/i).replace(/,/g, ""),
  );
  const due = pick(/due\s*(?:date|on)?\s*[:-]?\s*(\d{4}-\d{2}-\d{2})/i);
  return {
    supplier: pick(/^(?:from|supplier|vendor|bill\s*from)\s*[:-]\s*(.+)$/im),
    number: pick(/invoice\s*(?:no\.?|number|#)?\s*[:#]?\s*([A-Za-z0-9][A-Za-z0-9\-/]{2,})/i),
    amount: Number.isFinite(amount) ? amount : 0,
    dueOn: due || null,
    po: pick(/\b(?:po|purchase\s*order)\s*(?:no\.?|number|#)?\s*[:#]?\s*([A-Za-z0-9][A-Za-z0-9-]{1,})/i),
    ...readTerms(text),
  };
}

/** Early-pay terms such as "2/10 net 30" or "2% if paid within 10 days". */
export function readTerms(text: string): { discountPct: number; discountDays: number } {
  const found =
    /(\d+(?:\.\d+)?)\s*\/\s*(\d{1,3})\s*,?\s*net\s*(\d{1,3})/i.exec(text) ??
    /(\d+(?:\.\d+)?)\s*%\s*(?:discount\s*)?(?:if\s+paid\s+)?(?:within|in)\s*(\d{1,3})\s*days/i.exec(text);
  if (!found) return { discountPct: 0, discountDays: 0 };
  const pct = Number(found[1]);
  const days = Number(found[2]);
  return pct > 0 && pct <= 50 && days > 0 && days <= 120 ? { discountPct: pct, discountDays: days } : { discountPct: 0, discountDays: 0 };
}
