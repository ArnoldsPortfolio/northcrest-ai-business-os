import type {
  Cards,
  Cash,
  CashItem,
  CashSide,
  Flag,
  FocusItem,
  MatchOption,
  NextAction,
  Payable,
  PayableState,
  Receivable,
  ReceivableState,
  ReviewItem,
  SpendRecord,
} from "./types";

/**
 * The invoice rules in one place, for the demo data. They mirror packages/invoicing/northcrest_invoicing/rules.py,
 * so the demo desk answers the way the real one does.
 */

export const DUE_SOON_DAYS = 7;

export type RawInvoice = {
  id: string;
  number: string;
  title: string;
  contactId: string | null;
  customer: string;
  email: string;
  status: "draft" | "sent" | "partially_paid" | "paid" | "disputed";
  total: number;
  balance: number;
  dueOn: string | null;
  viewed: boolean;
  owner: string;
  disputeReason: string | null;
  remindersOn: boolean;
  lastReminderAt: string | null;
  payLink: string | null;
  sentAt: string | null;
  failedPayments: number;
  issuedOn?: string | null;
  paidOn?: string | null;
};

export type RawPayable = {
  id: string;
  seq: number;
  supplier: string;
  number: string;
  amount: number;
  dueOn: string | null;
  receivedOn: string;
  status: "received" | "awaiting_approval" | "scheduled" | "paid" | "blocked";
  source: string;
  approver: string;
  approvedAt: string | null;
  scheduledFor: string | null;
  paidOn: string | null;
  poNumber: string;
  spendId: string | null;
  blockReason: string;
  cleared: string[];
  category?: string;
  discountPct?: number;
  discountDays?: number;
};

export function addDays(iso: string, days: number): string {
  const date = new Date(`${iso}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

export function daysBetween(from: string, to: string): number {
  return Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000);
}

export const cents = (value: number) => Math.round(value * 100) / 100;

export function receivableState(inv: RawInvoice, today: string): ReceivableState {
  if (inv.status === "draft") return "draft";
  if (inv.status === "paid" || (inv.balance <= 0 && inv.total > 0)) return "paid";
  if (inv.status === "disputed") return "disputed";
  if (inv.dueOn && inv.dueOn < today) return "overdue";
  if (inv.balance < inv.total) return "partially_paid";
  return inv.viewed ? "viewed" : "sent";
}

export function daysOverdue(inv: RawInvoice, today: string): number {
  const state = receivableState(inv, today);
  if (!inv.dueOn || state === "draft" || state === "paid") return 0;
  return Math.max(daysBetween(inv.dueOn, today), 0);
}

export function missingCustomerFields(inv: RawInvoice): string[] {
  const missing: string[] = [];
  if (!inv.contactId) missing.push("a customer");
  if (!inv.dueOn) missing.push("a due date");
  if (inv.total <= 0) missing.push("an amount");
  return missing;
}

export function receivableFlags(inv: RawInvoice, today: string): Flag[] {
  const state = receivableState(inv, today);
  if (state === "paid") return [];
  const flags: Flag[] = [];
  if (state === "disputed")
    flags.push({ key: "dispute", label: "Disputed", detail: inv.disputeReason || "The customer disputes this invoice." });
  if (inv.failedPayments > 0)
    flags.push({ key: "failed_payment", label: "Payment failed", detail: "A payment attempt on this invoice failed." });
  const missing = missingCustomerFields(inv);
  if (missing.length) flags.push({ key: "missing_info", label: "Missing information", detail: `Add ${missing.join(", ")}.` });
  return flags;
}

const FIXED: Record<string, NextAction> = {
  disputed: { key: "resolve", label: "Resolve dispute" },
  draft: { key: "send", label: "Send invoice" },
  paid: { key: "none", label: "Nothing to do" },
  overdue: { key: "remind", label: "Send reminder" },
};

export function receivableNextAction(inv: RawInvoice, today: string): NextAction {
  const state = receivableState(inv, today);
  const keys = receivableFlags(inv, today).map((flag) => flag.key);
  if (keys.includes("missing_info")) return { key: "fix", label: "Add missing details" };
  if (keys.includes("failed_payment")) return { key: "remind", label: "Follow up on failed payment" };
  if (FIXED[state]) return FIXED[state];
  if (inv.dueOn && daysBetween(today, inv.dueOn) <= 3) return { key: "remind", label: "Send reminder" };
  if (state === "partially_paid") return { key: "payment", label: "Record payment" };
  return { key: "wait", label: "Waiting for payment" };
}

export function isDueSoon(inv: RawInvoice, today: string): boolean {
  const state = receivableState(inv, today);
  return (
    !!inv.dueOn && ["sent", "viewed", "partially_paid"].includes(state) && inv.dueOn >= today && inv.dueOn <= addDays(today, DUE_SOON_DAYS)
  );
}

export function receivableRow(inv: RawInvoice, today: string): Receivable {
  return {
    id: inv.id,
    number: inv.number,
    title: inv.title,
    customer: inv.customer,
    contactId: inv.contactId,
    state: receivableState(inv, today),
    total: inv.total,
    balance: inv.balance,
    paid: cents(inv.total - inv.balance),
    dueOn: inv.dueOn,
    daysOverdue: daysOverdue(inv, today),
    dueSoon: isDueSoon(inv, today),
    owner: inv.owner,
    nextAction: receivableNextAction(inv, today),
    flags: receivableFlags(inv, today),
    remindersOn: inv.remindersOn,
    lastReminderAt: inv.lastReminderAt,
    payLink: inv.payLink,
    sentAt: inv.sentAt,
    issuedOn: inv.issuedOn ?? null,
    paidOn: inv.paidOn ?? null,
  };
}

// suppliers -----------------------------------------------------------------

export function missingSupplierFields(inv: RawPayable): string[] {
  const missing: string[] = [];
  if (!inv.supplier.trim()) missing.push("a supplier");
  if (!inv.number.trim()) missing.push("an invoice number");
  if (inv.amount <= 0) missing.push("an amount");
  if (!inv.dueOn) missing.push("a due date");
  return missing;
}

function duplicateFlag(inv: RawPayable, others: RawPayable[]): Flag[] {
  for (const other of others) {
    if (other.id === inv.id || other.supplier.trim().toLowerCase() !== inv.supplier.trim().toLowerCase() || !inv.supplier.trim()) continue;
    if (other.seq > inv.seq) continue;
    const sameNumber = !!inv.number && inv.number === other.number;
    const sameAmount = inv.amount > 0 && inv.amount === other.amount && Math.abs(daysBetween(other.receivedOn, inv.receivedOn)) <= 30;
    if (sameNumber || sameAmount) {
      return [
        {
          key: "duplicate",
          label: "Possible duplicate",
          detail: `Invoice ${other.number || "(no number)"} from ${other.supplier} for $${other.amount.toFixed(2)} is already on file.`,
        },
      ];
    }
  }
  return [];
}

function mismatchFlag(inv: RawPayable, spend: SpendRecord[]): Flag[] {
  const matched = spend.find((row) => row.id === inv.spendId);
  if (matched) {
    if (Math.abs(matched.amount - inv.amount) > 0.009) {
      return [
        {
          key: "mismatch",
          label: "Total does not match",
          detail: `The invoice is $${inv.amount.toFixed(2)} but ${matched.number} is $${matched.amount.toFixed(2)}.`,
        },
      ];
    }
    return [];
  }
  const claimed = inv.poNumber.trim();
  if (claimed && !spend.some((row) => row.number === claimed)) {
    return [{ key: "mismatch", label: "Purchase order not found", detail: `The invoice cites ${claimed}, which is not on file.` }];
  }
  return [];
}

/** Flags that stop approval and payment until a person deals with them. */
export function gatingFlags(inv: RawPayable, others: RawPayable[], spend: SpendRecord[]): Flag[] {
  const missing = missingSupplierFields(inv);
  const flags: Flag[] = missing.length ? [{ key: "missing_info", label: "Missing information", detail: `Add ${missing.join(", ")}.` }] : [];
  flags.push(...duplicateFlag(inv, others), ...mismatchFlag(inv, spend));
  return flags.filter((flag) => flag.key === "missing_info" || !inv.cleared.includes(flag.key));
}

export function payableState(inv: RawPayable, today: string): PayableState {
  if (inv.status === "paid" || inv.status === "blocked") return inv.status;
  if (inv.dueOn && inv.dueOn < today) return "overdue";
  return inv.status;
}

export function payableDueDate(inv: RawPayable): string | null {
  return inv.scheduledFor || inv.dueOn;
}

export function payableDueSoon(inv: RawPayable, today: string): boolean {
  const when = payableDueDate(inv);
  return inv.status !== "paid" && !!when && when <= addDays(today, DUE_SOON_DAYS);
}

export function payableAttention(inv: RawPayable, gating: Flag[], today: string): Flag[] {
  if (inv.status === "paid") return [];
  const flags = [...gating];
  if (inv.status === "blocked")
    flags.push({ key: "blocked", label: "Blocked", detail: inv.blockReason || "A person blocked this invoice." });
  if (inv.status === "awaiting_approval" && payableDueSoon(inv, today)) {
    flags.push({ key: "approval_hold", label: "Approval hold", detail: "Payment is due soon and no one has approved it yet." });
  }
  return flags;
}

export function payableNextAction(inv: RawPayable, gating: Flag[], today: string): NextAction {
  const state = payableState(inv, today);
  if (gating.some((flag) => flag.key === "missing_info")) return { key: "fix", label: "Add missing details" };
  if (gating.length) return { key: "review", label: `Review ${gating[0].label.toLowerCase()}` };
  if (state === "blocked") return { key: "unblock", label: "Resolve the block" };
  if (state === "paid") return { key: "none", label: "Nothing to do" };
  if (!inv.approvedAt) return { key: "approve", label: inv.status === "awaiting_approval" ? "Approve" : "Send for approval" };
  if (inv.status === "scheduled") return { key: "pay", label: "Mark paid" };
  return { key: "schedule", label: "Schedule payment" };
}

export function payableRow(inv: RawPayable, all: RawPayable[], spend: SpendRecord[], today: string): Payable {
  const gating = gatingFlags(inv, all, spend);
  const matched = spend.find((row) => row.id === inv.spendId);
  return {
    id: inv.id,
    supplier: inv.supplier,
    number: inv.number,
    amount: inv.amount,
    dueOn: inv.dueOn,
    receivedOn: inv.receivedOn,
    scheduledFor: inv.scheduledFor,
    paidOn: inv.paidOn,
    state: payableState(inv, today),
    status: inv.status,
    approver: inv.approver,
    approved: !!inv.approvedAt,
    approval: inv.approvedAt ? "approved" : inv.status === "awaiting_approval" ? "waiting" : "not requested",
    poNumber: inv.poNumber,
    matchedTo: matched ? `${matched.kind === "purchase_order" ? "PO" : "Expense"} ${matched.number}` : "",
    blockReason: inv.blockReason,
    source: inv.source,
    category: inv.category ?? "Other",
    discountPct: inv.discountPct ?? 0,
    discountDays: inv.discountDays ?? 0,
    nextAction: payableNextAction(inv, gating, today),
    flags: payableAttention(inv, gating, today),
    dueSoon: payableDueSoon(inv, today),
    daysOverdue: inv.dueOn && inv.status !== "paid" && inv.dueOn < today ? daysBetween(inv.dueOn, today) : 0,
  };
}

// dashboard -------------------------------------------------------------------

export const OPEN_CUSTOMER: ReceivableState[] = ["sent", "viewed", "partially_paid", "overdue", "disputed"];

const sum = (rows: number[]) => cents(rows.reduce((total, value) => total + value, 0));

export function buildCards(receivables: Receivable[], payables: Payable[], toReview: number, today: string): Cards {
  const open = receivables.filter((row) => OPEN_CUSTOMER.includes(row.state));
  const overdue = open.filter((row) => row.daysOverdue > 0);
  const soon = receivables.filter((row) => row.dueSoon);
  const paySoon = payables.filter((row) => row.dueSoon);
  const reasons: Record<string, number> = {};
  const attention = [...receivables, ...payables].filter((row) => row.flags.length > 0);
  for (const row of attention) for (const flag of row.flags) reasons[flag.key] = (reasons[flag.key] ?? 0) + 1;
  const to = addDays(today, DUE_SOON_DAYS);
  return {
    outstanding: {
      amount: sum(open.map((r) => r.balance)),
      count: open.length,
      invoiced: sum(open.map((r) => r.total)),
      paid: sum(open.map((r) => r.paid)),
    },
    overdue: {
      amount: sum(overdue.map((r) => r.balance)),
      count: overdue.length,
      oldestDays: Math.max(0, ...overdue.map((r) => r.daysOverdue)),
    },
    dueSoon: { amount: sum(soon.map((r) => r.balance)), count: soon.length, from: today, to },
    payablesDue: {
      amount: sum(paySoon.map((r) => r.amount)),
      count: paySoon.length,
      overdueAmount: sum(paySoon.filter((r) => r.state === "overdue").map((r) => r.amount)),
      to,
    },
    needsAttention: { count: attention.length, reasons, toReview },
  };
}

export function buildFocus(receivables: Receivable[], payables: Payable[]): FocusItem[] {
  const items: FocusItem[] = [];
  for (const row of receivables) {
    if (row.state === "paid" || row.nextAction.key === "none" || row.nextAction.key === "wait") continue;
    items.push(focusItem("customer", row, row.balance, row.customer || "No customer", row.owner));
  }
  for (const row of payables) {
    if (row.state === "paid" || row.nextAction.key === "none") continue;
    if (row.flags.length || row.dueSoon || row.state === "blocked")
      items.push(focusItem("supplier", row, row.amount, row.supplier || "No supplier", row.approver));
  }
  return items.sort((a, b) => b.urgency - a.urgency || b.amount - a.amount).slice(0, 8);
}

function focusItem(kind: "customer" | "supplier", row: Receivable | Payable, amount: number, who: string, owner: string): FocusItem {
  const urgency = (row.flags.length ? 3 : 0) + (row.daysOverdue > 0 ? 2 : 0) + (row.dueSoon ? 1 : 0);
  const why = row.flags[0]?.label ?? (row.daysOverdue > 0 ? "Overdue" : "Due soon");
  return {
    kind,
    id: row.id,
    number: row.number,
    who,
    amount,
    why,
    dueOn: row.dueOn,
    owner: owner || "Unassigned",
    nextAction: row.nextAction,
    urgency,
  };
}

const emptySide = (): CashSide => ({ invoiced: 0, paid: 0, expected: 0, items: [] });

function addTo(side: CashSide | undefined, item: CashItem, invoiced: number) {
  if (!side) return;
  side.expected = cents(side.expected + item.amount);
  side.invoiced = cents(side.invoiced + invoiced);
  side.items.push(item);
}

export type PaidEvent = { day: string; amount: number; direction: "in" | "out" };

export function buildCash(receivables: Receivable[], payables: Payable[], paid: PaidEvent[], today: string, days: number): Cash {
  const from = addDays(today, -7);
  const to = addDays(today, days);
  const buckets = new Map<string, { date: string; incoming: CashSide; outgoing: CashSide }>();
  for (let n = 0; n <= daysBetween(from, to); n++)
    buckets.set(addDays(from, n), { date: addDays(from, n), incoming: emptySide(), outgoing: emptySide() });
  const overdue = { incoming: emptySide(), outgoing: emptySide() };
  for (const row of receivables) {
    if (row.state === "draft" || row.state === "paid" || !row.dueOn || row.balance <= 0) continue;
    const item: CashItem = {
      kind: "customer",
      id: row.id,
      label: row.customer,
      number: row.number,
      amount: row.balance,
      on: row.dueOn,
      held: row.flags.length > 0 || row.state === "disputed",
    };
    addTo(row.dueOn < today ? overdue.incoming : buckets.get(row.dueOn)?.incoming, item, row.total);
  }
  for (const row of payables) {
    const when = row.scheduledFor || row.dueOn;
    if (row.state === "paid" || !when) continue;
    const item: CashItem = {
      kind: "supplier",
      id: row.id,
      label: row.supplier,
      number: row.number,
      amount: row.amount,
      on: when,
      held: row.flags.length > 0,
    };
    addTo(when < today ? overdue.outgoing : buckets.get(when)?.outgoing, item, row.amount);
  }
  for (const event of paid) {
    const side = buckets.get(event.day)?.[event.direction === "in" ? "incoming" : "outgoing"];
    if (side) side.paid = cents(side.paid + event.amount);
  }
  const list = [...buckets.values()];
  const incoming = cents(list.reduce((t, d) => t + d.incoming.expected, 0) + overdue.incoming.expected);
  const outgoing = cents(list.reduce((t, d) => t + d.outgoing.expected, 0) + overdue.outgoing.expected);
  return {
    today,
    from,
    to,
    overdue,
    days: list,
    totals: {
      incomingExpected: incoming,
      outgoingExpected: outgoing,
      incomingPaid: cents(list.reduce((t, d) => t + d.incoming.paid, 0)),
      outgoingPaid: cents(list.reduce((t, d) => t + d.outgoing.paid, 0)),
      netExpected: cents(incoming - outgoing),
    },
  };
}

// review -----------------------------------------------------------------------

const REVIEW_KEYS = ["dispute", "failed_payment", "missing_info", "duplicate", "mismatch", "blocked"];

export function buildReview(
  receivables: Receivable[],
  payables: Payable[],
  payments: { id: string; amount: number; receivedOn: string }[],
  open: MatchOption[],
): ReviewItem[] {
  const items: ReviewItem[] = [];
  for (const row of receivables) {
    for (const flag of row.flags.filter((f) => REVIEW_KEYS.includes(f.key))) {
      items.push({
        kind: "customer",
        id: row.id,
        number: row.number,
        who: row.customer || "Unknown",
        amount: row.balance,
        reason: flag.key,
        label: flag.label,
        detail: flag.detail,
        owner: row.owner || "Unassigned",
        suggestion: null,
      });
    }
  }
  for (const row of payables) {
    for (const flag of row.flags.filter((f) => REVIEW_KEYS.includes(f.key))) {
      items.push({
        kind: "supplier",
        id: row.id,
        number: row.number,
        who: row.supplier || "Unknown",
        amount: row.amount,
        reason: flag.key,
        label: flag.label,
        detail: flag.detail,
        owner: row.approver || "Unassigned",
        suggestion: null,
      });
    }
  }
  for (const pay of payments) {
    const matches = open.filter((item) => cents(item.balance) === cents(pay.amount));
    const verdict = matches.length === 1 ? "confident" : matches.length ? "ambiguous" : "none";
    const detail = {
      confident: "One open invoice has exactly this balance. Confirm it to apply the payment.",
      ambiguous: `${matches.length} open invoices have this balance. Pick the right one.`,
      none: "No open invoice has this balance. Pick one or leave it unmatched.",
    }[verdict];
    items.push({
      kind: "payment",
      id: pay.id,
      number: "",
      who: "Payment received",
      amount: pay.amount,
      reason: "unmatched_payment",
      label: "Payment needs a match",
      detail,
      owner: "Unassigned",
      suggestion: { verdict, matches, receivedOn: pay.receivedOn, open: open.slice(0, 40) },
    });
  }
  return items;
}

export function nextRun(current: string, cadence: string): string {
  if (cadence === "weekly") return addDays(current, 7);
  const months = cadence === "quarterly" ? 3 : 1;
  const [year, month, day] = current.split("-").map(Number);
  const index = month - 1 + months;
  const y = year + Math.floor(index / 12);
  const m = (index % 12) + 1;
  return `${y}-${String(m).padStart(2, "0")}-${String(Math.min(day, 28)).padStart(2, "0")}`;
}
