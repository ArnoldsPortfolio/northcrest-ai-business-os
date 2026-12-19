// Finance insights worked out from the invoice lists. Pure functions: the same rows always give the same answer,
// and every figure carries the invoices behind it so a person can check it.
import { OPEN_CUSTOMER, addDays, daysBetween } from "./engine";
import type { BankLine, ComplianceItem, Expense, Payable, Receivable, ReviewItem, Section } from "./types";

export type Ref = { kind: "customer" | "supplier"; id: string; label: string; amount: number };
const round = (value: number) => Math.round(value * 100) / 100;
const sum = (values: number[]) => round(values.reduce((total, value) => total + value, 0));
const unpaidBills = (bills: Payable[]) => bills.filter((bill) => bill.state !== "paid" && bill.amount > 0);
const openInvoices = (rows: Receivable[]) => rows.filter((row) => OPEN_CUSTOMER.includes(row.state) && row.balance > 0);
const median = (values: number[]) => {
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
};
const usdText = (value: number) =>
  value.toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: value % 1 === 0 ? 0 : 2 });
const invoiceRef = (row: Receivable, amount = row.balance): Ref => ({
  kind: "customer",
  id: row.id,
  label: `${row.number} ${row.customer}`.trim(),
  amount,
});
const billRef = (bill: Payable): Ref => ({
  kind: "supplier",
  id: bill.id,
  label: `${bill.number || "No number"} ${bill.supplier}`.trim(),
  amount: bill.amount,
});

// aging ---------------------------------------------------------------------------

export const BUCKETS = ["Not yet due", "1–30 days late", "31–60 days late", "Over 60 days late"] as const;
export type AgingRow = { name: string; amounts: number[]; total: number; oldestDays: number; refs: Ref[] };
export type Aging = { totals: number[]; total: number; rows: AgingRow[] };

const bucketOf = (daysLate: number) => (daysLate <= 0 ? 0 : daysLate <= 30 ? 1 : daysLate <= 60 ? 2 : 3);

function age(entries: { name: string; amount: number; daysLate: number; ref: Ref }[]): Aging {
  const byName = new Map<string, AgingRow>();
  for (const entry of entries) {
    const row = byName.get(entry.name) ?? { name: entry.name, amounts: [0, 0, 0, 0], total: 0, oldestDays: 0, refs: [] };
    const slot = bucketOf(entry.daysLate);
    row.amounts[slot] = round(row.amounts[slot] + entry.amount);
    row.total = round(row.total + entry.amount);
    row.oldestDays = Math.max(row.oldestDays, entry.daysLate);
    row.refs.push(entry.ref);
    byName.set(entry.name, row);
  }
  const rows = [...byName.values()].sort((a, b) => b.total - a.total);
  const totals = BUCKETS.map((_, index) => sum(rows.map((row) => row.amounts[index])));
  return { totals, total: sum(totals), rows };
}

export function agingReceivables(rows: Receivable[]): Aging {
  return age(
    openInvoices(rows).map((row) => ({
      name: row.customer || "No customer",
      amount: row.balance,
      daysLate: row.daysOverdue,
      ref: invoiceRef(row),
    })),
  );
}

export function agingPayables(rows: Payable[]): Aging {
  return age(
    unpaidBills(rows).map((row) => ({
      name: row.supplier || "Unknown supplier",
      amount: row.amount,
      daysLate: row.daysOverdue,
      ref: billRef(row),
    })),
  );
}

// slow payers -----------------------------------------------------------------------

export type SlowPayer = {
  customer: string;
  invoices: number;
  averageLate: number;
  lateShare: number;
  openBalance: number;
  reason: string;
  refs: Ref[];
};

/** Days after the due date that each customer has paid, from invoices that are already paid. Negative means early. */
export function paymentHabits(rows: Receivable[]) {
  const habits = new Map<string, { late: number[]; refs: Ref[] }>();
  for (const row of rows) {
    if (row.state !== "paid" || !row.paidOn || !row.dueOn || !row.customer) continue;
    const entry = habits.get(row.customer) ?? { late: [], refs: [] };
    entry.late.push(daysBetween(row.dueOn, row.paidOn));
    entry.refs.push(invoiceRef(row, row.total));
    habits.set(row.customer, entry);
  }
  return habits;
}

export function slowPayers(rows: Receivable[]): SlowPayer[] {
  const open = new Map<string, number>();
  for (const row of openInvoices(rows)) open.set(row.customer, round((open.get(row.customer) ?? 0) + row.balance));
  const found: SlowPayer[] = [];
  for (const [customer, entry] of paymentHabits(rows)) {
    const average = Math.round(entry.late.reduce((a, b) => a + b, 0) / entry.late.length);
    if (average < 7) continue;
    const count = entry.late.length;
    const lateShare = entry.late.filter((days) => days > 0).length / count;
    found.push({
      customer,
      invoices: count,
      averageLate: average,
      lateShare,
      openBalance: open.get(customer) ?? 0,
      reason: `Paid ${count} invoice${count === 1 ? "" : "s"} on average ${average} days after the due date; ${Math.round(lateShare * 100)}% were late.`,
      refs: entry.refs,
    });
  }
  return found.sort((a, b) => b.averageLate - a.averageLate);
}

// KPIs ----------------------------------------------------------------------------------

export type Kpi = { key: string; label: string; value: number | null; unit: "days" | "usd"; how: string; refs: Ref[] };
export type TrendMonth = { month: string; label: string; amount: number; refs: Ref[] };
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const monthLabel = (month: string) => `${MONTHS[Number(month.slice(5, 7)) - 1]} ${month.slice(0, 4)}`;

export function buildKpis(receivables: Receivable[], payables: Payable[], today: string): { kpis: Kpi[]; trend: TrendMonth[] } {
  const since = addDays(today, -90);
  const billed = receivables.filter((row) => row.state !== "draft" && row.issuedOn && row.issuedOn >= since);
  const open = openInvoices(receivables);
  const openTotal = sum(open.map((row) => row.balance));
  const billedTotal = sum(billed.map((row) => row.total));
  const bought = payables.filter((row) => row.receivedOn && row.receivedOn >= since);
  const unpaid = unpaidBills(payables);
  const unpaidTotal = sum(unpaid.map((row) => row.amount));
  const boughtTotal = sum(bought.map((row) => row.amount));
  const collected = receivables.filter((row) => row.state === "paid" && row.paidOn && row.issuedOn);
  const kpis: Kpi[] = [
    {
      key: "dso",
      label: "Days to get paid (DSO)",
      value: billedTotal > 0 ? Math.round((openTotal / billedTotal) * 90) : null,
      unit: "days",
      how: `${usdText(openTotal)} still owed to you ÷ ${usdText(billedTotal)} invoiced in the last 90 days × 90 days.`,
      refs: open.map((row) => invoiceRef(row)),
    },
    {
      key: "collect",
      label: "Average days from invoice to payment",
      value: collected.length
        ? Math.round(
            collected.reduce((total, row) => total + daysBetween(row.issuedOn as string, row.paidOn as string), 0) / collected.length,
          )
        : null,
      unit: "days",
      how: `The average over ${collected.length} paid invoice${collected.length === 1 ? "" : "s"}: payment date minus the date it was issued.`,
      refs: collected.map((row) => invoiceRef(row, row.total)),
    },
    {
      key: "dpo",
      label: "Days you take to pay (DPO)",
      value: boughtTotal > 0 ? Math.round((unpaidTotal / boughtTotal) * 90) : null,
      unit: "days",
      how: `${usdText(unpaidTotal)} of unpaid bills ÷ ${usdText(boughtTotal)} of bills received in the last 90 days × 90 days.`,
      refs: unpaid.map(billRef),
    },
    {
      key: "capital",
      label: "Owed to you minus owed by you",
      value: round(openTotal - unpaidTotal),
      unit: "usd",
      how: `${usdText(openTotal)} of open customer invoices minus ${usdText(unpaidTotal)} of unpaid supplier bills. This is a working-capital estimate, not your bank balance.`,
      refs: [...open.map((row) => invoiceRef(row)), ...unpaid.map(billRef)],
    },
  ];
  return { kpis, trend: revenueTrend(receivables, today) };
}

export function monthKeys(today: string): string[] {
  const months: string[] = [];
  let cursor = today.slice(0, 7);
  for (let index = 0; index < 6; index += 1) {
    months.unshift(cursor);
    const year = Number(cursor.slice(0, 4));
    const month = Number(cursor.slice(5, 7));
    cursor = month === 1 ? `${year - 1}-12` : `${year}-${String(month - 1).padStart(2, "0")}`;
  }
  return months;
}

function revenueTrend(receivables: Receivable[], today: string): TrendMonth[] {
  const months = monthKeys(today).map((month) => ({ month, label: monthLabel(month), amount: 0, refs: [] as Ref[] }));
  for (const row of receivables) {
    if (row.state === "draft") continue;
    const bucket = months.find((item) => row.issuedOn?.startsWith(item.month));
    if (!bucket) continue;
    bucket.amount = round(bucket.amount + row.total);
    bucket.refs.push(invoiceRef(row, row.total));
  }
  return months;
}

// 13-week cash forecast -----------------------------------------------------------------------

export type ForecastOptions = { lateDays: number; delayBillDays: number; includeDisputed: boolean; opening: number | null };
export type ForecastItem = Ref & { on: string; why: string };
export type ForecastWeek = {
  index: number;
  start: string;
  end: string;
  inflow: number;
  outflow: number;
  net: number;
  running: number | null;
  items: ForecastItem[];
};
export type Left = Ref & { reason: string };
export type Forecast = {
  weeks: ForecastWeek[];
  inflow: number;
  outflow: number;
  net: number;
  lowest: { week: number; amount: number } | null;
  left: Left[];
  assumptions: string[];
};

export const WEEKS = 13;
export const DEFAULT_FORECAST: ForecastOptions = { lateDays: 0, delayBillDays: 0, includeDisputed: false, opening: null };

export function buildForecast(receivables: Receivable[], payables: Payable[], today: string, options: ForecastOptions): Forecast {
  const habits = paymentHabits(receivables);
  const weeks: ForecastWeek[] = Array.from({ length: WEEKS }, (_, index) => ({
    index,
    start: addDays(today, index * 7),
    end: addDays(today, index * 7 + 6),
    inflow: 0,
    outflow: 0,
    net: 0,
    running: null,
    items: [],
  }));
  const left: Left[] = [];
  const place = (item: ForecastItem, direction: "in" | "out") => {
    const week = weeks[Math.floor(daysBetween(today, item.on) / 7)];
    if (!week) return false;
    week.items.push(item);
    if (direction === "in") week.inflow = round(week.inflow + item.amount);
    else week.outflow = round(week.outflow + item.amount);
    return true;
  };
  for (const row of openInvoices(receivables)) {
    const who = invoiceRef(row);
    if (row.state === "disputed" && !options.includeDisputed) {
      left.push({ ...who, reason: "In dispute. Not counted until it is settled." });
      continue;
    }
    if (!row.dueOn) {
      left.push({ ...who, reason: "No due date, so there is no way to say when it will be paid." });
      continue;
    }
    const habit = habits.get(row.customer);
    const usual = habit ? Math.max(0, Math.round(habit.late.reduce((a, b) => a + b, 0) / habit.late.length)) : 0;
    const planned = addDays(row.dueOn, usual + options.lateDays);
    const overdue = planned < today;
    const on = overdue ? addDays(today, 7 + options.lateDays) : planned;
    const why = overdue
      ? "Already past due. Assumed paid one week from now."
      : `Due ${row.dueOn}${usual ? `, plus ${usual} days because this customer usually pays that late` : ""}${options.lateDays ? `, plus ${options.lateDays} days in this scenario` : ""}.`;
    if (!place({ ...who, on, why }, "in")) left.push({ ...who, reason: "Expected after the 13 weeks." });
  }
  for (const bill of unpaidBills(payables)) {
    const who = billRef(bill);
    if (bill.flags.some((flag) => flag.key === "duplicate")) {
      left.push({ ...who, reason: "Possible duplicate. Not counted, so it is not paid twice on paper." });
      continue;
    }
    const date = bill.scheduledFor ?? bill.dueOn;
    if (!date) {
      left.push({ ...who, reason: "No due date." });
      continue;
    }
    const on = addDays(date < today ? today : date, options.delayBillDays);
    const why = `${bill.scheduledFor ? "Scheduled" : "Due"} ${date}${date < today ? ", already due, so counted today" : ""}${options.delayBillDays ? `, plus ${options.delayBillDays} days in this scenario` : ""}.`;
    if (!place({ ...who, on, why }, "out")) left.push({ ...who, reason: "Expected after the 13 weeks." });
  }
  let running = options.opening;
  let lowest: Forecast["lowest"] = null;
  for (const week of weeks) {
    week.net = round(week.inflow - week.outflow);
    if (running === null) continue;
    running = round(running + week.net);
    week.running = running;
    if (!lowest || running < lowest.amount) lowest = { week: week.index, amount: running };
  }
  return {
    weeks,
    inflow: sum(weeks.map((week) => week.inflow)),
    outflow: sum(weeks.map((week) => week.outflow)),
    net: sum(weeks.map((week) => week.net)),
    lowest,
    left,
    assumptions: [
      "Only invoices and bills you already have are counted. New sales, payroll, taxes and recurring invoices not yet created are not in this forecast.",
      "A customer is expected to pay as late as they have paid before. With no history, on the due date.",
      "Bills are paid on their scheduled or due date. A bill that is already due is counted today.",
      "The starting cash is what you type. No bank is connected.",
    ],
  };
}

// anomalies ----------------------------------------------------------------------------------

export type Anomaly = {
  kind: "customer" | "supplier";
  id: string;
  who: string;
  number: string;
  amount: number;
  severity: "high" | "medium";
  reasons: string[];
  unusual: boolean;
};

export function findAnomalies(receivables: Receivable[], payables: Payable[]): Anomaly[] {
  const found: Anomaly[] = [];
  for (const bill of unpaidBills(payables)) {
    const reasons: string[] = [];
    let unusual = false;
    const name = bill.supplier.trim().toLowerCase();
    const earlier = payables.filter(
      (other) =>
        other.id !== bill.id &&
        other.supplier.trim().toLowerCase() === name &&
        other.amount > 0 &&
        (other.receivedOn ?? "") <= (bill.receivedOn ?? ""),
    );
    if (name && earlier.length >= 2) {
      const usual = median(earlier.map((other) => other.amount));
      if (bill.amount >= usual * 2 && bill.amount - usual >= 200) {
        reasons.push(
          `The amount is ${(bill.amount / usual).toFixed(1)} times what ${bill.supplier} usually bills (${usdText(round(usual))}, from ${earlier.length} earlier invoices).`,
        );
        unusual = true;
      }
    }
    if (name && earlier.length === 0 && bill.amount >= 1000) {
      reasons.push(`This is the first invoice from ${bill.supplier} and it is over $1,000.`);
      unusual = true;
    }
    for (const flag of bill.flags) if (flag.key === "duplicate" || flag.key === "mismatch") reasons.push(`${flag.label}: ${flag.detail}`);
    if (reasons.length)
      found.push({
        kind: "supplier",
        id: bill.id,
        who: bill.supplier || "Unknown supplier",
        number: bill.number,
        amount: bill.amount,
        severity: reasons.length > 1 || bill.amount >= 1000 ? "high" : "medium",
        reasons,
        unusual,
      });
  }
  for (const row of openInvoices(receivables)) {
    const failed = row.flags.find((flag) => flag.key === "failed_payment");
    if (failed)
      found.push({
        kind: "customer",
        id: row.id,
        who: row.customer,
        number: row.number,
        amount: row.balance,
        severity: "medium",
        reasons: [`${failed.label}: ${failed.detail}`],
        unusual: false,
      });
  }
  return found.sort((a, b) => (a.severity === b.severity ? b.amount - a.amount : a.severity === "high" ? -1 : 1));
}

// month-end close -----------------------------------------------------------------------------

export type Go = { section: Section; filter?: string };
export type CloseTask = { key: string; label: string; why: string; count: number; amount: number; owner: string; done: boolean; go: Go };
export type Variance = { label: string; change: number; text: string };
export type Close = { tasks: CloseTask[]; done: number; variances: Variance[]; month: string };

const people = (names: string[]) => [...new Set(names.filter(Boolean))].join(", ") || "Unassigned";

export function buildClose(
  receivables: Receivable[],
  payables: Payable[],
  review: ReviewItem[],
  today: string,
  extras: { expenses?: Expense[]; compliance?: ComplianceItem[]; bank?: BankLine[] } = {},
): Close {
  const make = (key: string, label: string, why: string, rows: { amount: number; owner: string }[], go: Go): CloseTask => ({
    key,
    label,
    why,
    count: rows.length,
    amount: sum(rows.map((row) => row.amount)),
    owner: people(rows.map((row) => row.owner)),
    done: rows.length === 0,
    go,
  });
  const customer = (row: Receivable) => ({ amount: row.balance, owner: row.owner });
  const bill = (row: Payable) => ({ amount: row.amount, owner: row.approver });
  const flagged = (keys: string[]) => (row: Receivable | Payable) => row.flags.some((flag) => keys.includes(flag.key));
  const payments = review.filter((item) => item.kind === "payment");
  const tasks = [
    make(
      "payments",
      "Match incoming payments to invoices",
      "A payment with no invoice cannot be counted as received.",
      payments.map((item) => ({ amount: item.amount, owner: item.owner || "Owner" })),
      { section: "review" },
    ),
    make(
      "approve",
      "Approve or reject supplier invoices",
      "Bills that no one has approved cannot be scheduled for payment.",
      payables.filter((row) => row.state === "awaiting_approval").map(bill),
      { section: "suppliers", filter: "awaiting_approval" },
    ),
    make(
      "stale",
      "Mark bills paid that are past their payment date",
      "The books show a bill as unpaid after its scheduled date has passed.",
      payables.filter((row) => row.state !== "paid" && row.scheduledFor && row.scheduledFor < today).map(bill),
      { section: "suppliers", filter: "scheduled" },
    ),
    make(
      "flags",
      "Clear duplicate and mismatch flags",
      "A person decides whether each flagged bill is real.",
      payables.filter(flagged(["duplicate", "mismatch"])).map(bill),
      { section: "suppliers", filter: "attention" },
    ),
    make(
      "disputes",
      "Settle disputed customer invoices",
      "A disputed amount may not be collected.",
      receivables.filter((row) => row.state === "disputed").map(customer),
      { section: "customers", filter: "disputed" },
    ),
    make(
      "missing",
      "Fill in missing details",
      "Invoices without a customer, due date or amount cannot be reported on.",
      [...receivables.filter(flagged(["missing_info"])).map(customer), ...payables.filter(flagged(["missing_info"])).map(bill)],
      { section: "review" },
    ),
    make(
      "drafts",
      "Send or delete draft invoices",
      "Work that is billed to no one is missing from revenue.",
      receivables.filter((row) => row.state === "draft").map(customer),
      { section: "customers", filter: "draft" },
    ),
    make(
      "late",
      "Chase invoices more than 30 days late",
      "These are the least likely to be paid without a call.",
      receivables.filter((row) => row.daysOverdue > 30 && row.state !== "disputed").map(customer),
      { section: "customers", filter: "overdue" },
    ),
    make(
      "expenses",
      "Approve or reject expenses",
      "An expense that no one has approved is not counted in your costs.",
      (extras.expenses ?? []).filter((row) => row.status === "submitted").map((row) => ({ amount: row.amount, owner: "Owner" })),
      { section: "expenses", filter: "submitted" },
    ),
    make(
      "bank",
      "Match bank lines to records",
      "A bank line with no record behind it cannot be counted or explained.",
      (extras.bank ?? []).filter((row) => row.status === "unmatched").map((row) => ({ amount: Math.abs(row.amount), owner: "Owner" })),
      { section: "bank", filter: "unmatched" },
    ),
    make(
      "compliance",
      "Tax and compliance dates due in the next 30 days",
      "Dates you entered that are overdue or close. Confirm each with your accountant.",
      (extras.compliance ?? []).filter((row) => !row.done && row.dueOn <= addDays(today, 30)).map(() => ({ amount: 0, owner: "Owner" })),
      { section: "close" },
    ),
    make(
      "unusual",
      "Look at unusual bills",
      "The amount is far from what the supplier usually bills.",
      findAnomalies([], payables)
        .filter((item) => item.unusual)
        .map((item) => ({ amount: item.amount, owner: "Owner" })),
      { section: "insights" },
    ),
  ];
  const trend = revenueTrend(receivables, today);
  const keys = monthKeys(today);
  const bills = keys.map((month) => sum(payables.filter((row) => row.receivedOn?.startsWith(month)).map((row) => row.amount)));
  const last = trend.length - 2;
  const variances: Variance[] = [];
  for (const [label, series] of [
    ["Invoiced", trend.map((item) => item.amount)],
    ["Bills received", bills],
  ] as const) {
    const now = series[last];
    const before = series[last - 1];
    if (before > 0 && Math.abs(now - before) >= 500 && Math.abs(now - before) / before >= 0.25) {
      const change = Math.round(((now - before) / before) * 100);
      variances.push({
        label,
        change,
        text: `${label} went ${change > 0 ? "up" : "down"} ${Math.abs(change)}% last month: ${usdText(before)} to ${usdText(now)}. Check that nothing is missing or counted twice.`,
      });
    }
  }
  return { tasks, done: tasks.filter((task) => task.done).length, variances, month: trend[last].label };
}

// plain-language summary --------------------------------------------------------------------------

export type SummaryLine = { text: string; go: Go; source: string };

export function buildSummary(
  receivables: Receivable[],
  payables: Payable[],
  review: ReviewItem[],
  forecast: Forecast,
  today: string,
): { title: string; lines: SummaryLine[] } {
  const open = openInvoices(receivables);
  const late = open.filter((row) => row.daysOverdue > 0);
  const oldest = [...late].sort((a, b) => b.daysOverdue - a.daysOverdue)[0];
  const unpaid = unpaidBills(payables);
  const waiting = unpaid.filter((row) => row.state === "awaiting_approval");
  const overdueBills = unpaid.filter((row) => row.daysOverdue > 0);
  const slow = slowPayers(receivables)[0];
  const lines: SummaryLine[] = [
    {
      text: `You are owed ${usdText(sum(open.map((row) => row.balance)))} across ${open.length} invoice${open.length === 1 ? "" : "s"}. ${usdText(sum(late.map((row) => row.balance)))} is past due${oldest ? `, the oldest by ${oldest.daysOverdue} days (${oldest.customer})` : ""}.`,
      go: { section: "customers", filter: "open" },
      source: `${open.length} customer invoices`,
    },
    {
      text: `You owe ${usdText(sum(unpaid.map((row) => row.amount)))} across ${unpaid.length} supplier bill${unpaid.length === 1 ? "" : "s"}. ${usdText(sum(overdueBills.map((row) => row.amount)))} is overdue and ${usdText(sum(waiting.map((row) => row.amount)))} still needs an approval.`,
      go: { section: "suppliers", filter: "open" },
      source: `${unpaid.length} supplier bills`,
    },
  ];
  if (slow)
    lines.push({
      text: `${slow.customer} pays about ${slow.averageLate} days late on average and owes ${usdText(slow.openBalance)} now.`,
      go: { section: "insights" },
      source: `${slow.invoices} paid invoices`,
    });
  lines.push({
    text: `Over the next 13 weeks, ${usdText(forecast.inflow)} is expected in and ${usdText(forecast.outflow)} out, a net of ${usdText(forecast.net)}. This covers only invoices and bills you already have.`,
    go: { section: "forecast" },
    source: "13-week forecast",
  });
  lines.push({
    text: review.length
      ? `${review.length} item${review.length === 1 ? "" : "s"} need a person to decide. Nothing in the queue is resolved automatically.`
      : "Nothing is waiting for a person to decide.",
    go: { section: "review" },
    source: "review queue",
  });
  return { title: `Summary for ${monthLabel(today.slice(0, 7))}, as of ${today}`, lines };
}
