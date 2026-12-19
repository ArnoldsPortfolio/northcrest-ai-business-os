// Costs, budgets, margin, burn, profitability and what-if scenarios. Pure functions over the same rows the screen shows,
// so every figure can list the records behind it. Nothing here moves money or changes a record.
import { addDays, daysBetween } from "./engine";
import type { Forecast } from "./insights";
import { type Ref, monthKeys, monthLabel } from "./insights";
import type { Budget, ComplianceItem, Expense, Payable, Receivable } from "./types";

export const CATEGORIES = [
  "Materials",
  "Fuel & vehicles",
  "Subcontractors",
  "Tools & equipment",
  "Software",
  "Insurance",
  "Marketing",
  "Office",
  "Other",
] as const;
export const DIRECT_COSTS: readonly string[] = ["Materials", "Fuel & vehicles", "Subcontractors"];
export const OWNER_ONLY_OVER = 500;

const round = (value: number) => Math.round(value * 100) / 100;
const sum = (values: number[]) => round(values.reduce((total, value) => total + value, 0));
export const money = (value: number) =>
  value.toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: value % 1 === 0 ? 0 : 2 });

/** Best-effort read of a receipt. Anything it cannot find stays empty so a person fills it in. */
export function readReceipt(text: string): { vendor: string; amount: number; spentOn: string | null } {
  const lines = text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  const labelled = /^(?:from|vendor|merchant|store)\s*[:-]\s*(.+)$/im.exec(text)?.[1]?.trim();
  const total = /(?:total\s*due|amount\s*due|balance\s*due|total|amount)\s*[:-]?\s*\$?\s*([0-9][0-9,]*(?:\.[0-9]{2})?)/i.exec(text)?.[1];
  const day = /(\d{4}-\d{2}-\d{2})/.exec(text)?.[1] ?? null;
  return { vendor: (labelled ?? lines[0] ?? "").slice(0, 160), amount: total ? Number(total.replace(/,/g, "")) : 0, spentOn: day };
}

// costs -----------------------------------------------------------------------------------

export type Cost = {
  kind: "expense" | "bill";
  id: string;
  vendor: string;
  date: string;
  category: string;
  amount: number;
  label: string;
  contactId: string | null;
  invoiceId: string | null;
};
export type LeftOut = { kind: "expense" | "bill"; id: string; label: string; amount: number; reason: string };

/** Approved expenses and supplier bills, by the date spent or received. Anything uncertain is listed as left out. */
export function costRecords(expenses: Expense[], payables: Payable[]): { costs: Cost[]; left: LeftOut[] } {
  const costs: Cost[] = [];
  const left: LeftOut[] = [];
  for (const row of expenses) {
    const label = `${row.vendor}${row.description ? ` · ${row.description}` : ""}`;
    if (row.status === "approved")
      costs.push({
        kind: "expense",
        id: row.id,
        vendor: row.vendor,
        date: row.spentOn,
        category: row.category,
        amount: row.amount,
        label,
        contactId: row.contactId,
        invoiceId: row.invoiceId,
      });
    else if (row.status === "submitted")
      left.push({ kind: "expense", id: row.id, label, amount: row.amount, reason: "Waiting for approval, so not counted yet." });
  }
  for (const bill of payables) {
    const label = `${bill.number || "No number"} ${bill.supplier}`.trim();
    const date = bill.receivedOn ?? bill.dueOn;
    if (bill.amount <= 0) continue;
    if (bill.flags.some((flag) => flag.key === "duplicate"))
      left.push({ kind: "bill", id: bill.id, label, amount: bill.amount, reason: "Possible duplicate, so not counted twice." });
    else if (!date)
      left.push({ kind: "bill", id: bill.id, label, amount: bill.amount, reason: "No date, so it cannot be placed in a month." });
    else
      costs.push({
        kind: "bill",
        id: bill.id,
        vendor: bill.supplier,
        date,
        category: bill.category || "Other",
        amount: bill.amount,
        label,
        contactId: null,
        invoiceId: null,
      });
  }
  return { costs, left };
}

export const costRef = (cost: Cost): Ref & { source: Cost["kind"] } => ({
  kind: "supplier",
  id: cost.id,
  label: `${cost.kind === "bill" ? "Bill" : "Expense"} · ${cost.label}`,
  amount: cost.amount,
  source: cost.kind,
});
export type CostRef = ReturnType<typeof costRef>;

// budgets ---------------------------------------------------------------------------------

export type BudgetLine = {
  category: string;
  budget: number;
  alertAtPct: number;
  spent: number;
  pct: number;
  projected: number;
  status: "ok" | "near" | "over";
  why: string;
  refs: CostRef[];
};
export type BudgetView = { lines: BudgetLine[]; unbudgeted: { category: string; spent: number }[]; month: string };

export function budgetStatus(budgets: Budget[], costs: Cost[], today: string): BudgetView {
  const month = today.slice(0, 7);
  const elapsed = Number(today.slice(8, 10));
  const year = Number(month.slice(0, 4));
  const monthNumber = Number(month.slice(5, 7));
  const daysInMonth = new Date(year, monthNumber, 0).getDate();
  const inMonth = costs.filter((cost) => cost.date.startsWith(month));
  const lines = budgets.map((budget): BudgetLine => {
    const rows = inMonth.filter((cost) => cost.category === budget.category);
    const spent = sum(rows.map((cost) => cost.amount));
    const pct = budget.monthlyAmount > 0 ? Math.round((spent / budget.monthlyAmount) * 100) : 0;
    const projected = round((spent / Math.max(elapsed, 1)) * daysInMonth);
    const status: BudgetLine["status"] = spent > budget.monthlyAmount ? "over" : pct >= budget.alertAtPct ? "near" : "ok";
    const pace = status === "ok" && projected > budget.monthlyAmount ? ` At this pace it reaches ${money(projected)} by month end.` : "";
    const why =
      status === "over"
        ? `${money(spent)} spent against a ${money(budget.monthlyAmount)} budget: ${money(round(spent - budget.monthlyAmount))} over.`
        : `${money(spent)} of ${money(budget.monthlyAmount)} (${pct}%) spent this month.${status === "near" ? ` That is past your ${budget.alertAtPct}% alert.` : ""}${pace}`;
    return {
      category: budget.category,
      budget: budget.monthlyAmount,
      alertAtPct: budget.alertAtPct,
      spent,
      pct,
      projected,
      status,
      why,
      refs: rows.map(costRef),
    };
  });
  const budgeted = new Set(budgets.map((budget) => budget.category));
  const other = new Map<string, number>();
  for (const cost of inMonth)
    if (!budgeted.has(cost.category)) other.set(cost.category, round((other.get(cost.category) ?? 0) + cost.amount));
  const unbudgeted = [...other].map(([category, spent]) => ({ category, spent })).sort((a, b) => b.spent - a.spent);
  const order = { over: 0, near: 1, ok: 2 };
  return { lines: lines.sort((a, b) => order[a.status] - order[b.status] || b.pct - a.pct), unbudgeted, month: monthLabel(month) };
}

// margin, burn, runway -----------------------------------------------------------------------

export type MarginMonth = {
  month: string;
  label: string;
  revenue: number;
  direct: number;
  other: number;
  margin: number | null;
  partial: boolean;
  revenueRefs: Ref[];
  costRefs: CostRef[];
};
export type Burn = { spend: number; collected: number; netBurn: number; months: number; runwayMonths: number | null; note: string };

export function marginByMonth(receivables: Receivable[], costs: Cost[], today: string): MarginMonth[] {
  const keys = monthKeys(today);
  return keys.map((month) => {
    const revenueRows = receivables.filter((row) => row.state !== "draft" && row.issuedOn?.startsWith(month));
    const costRows = costs.filter((cost) => cost.date.startsWith(month));
    const revenue = sum(revenueRows.map((row) => row.total));
    const direct = sum(costRows.filter((cost) => DIRECT_COSTS.includes(cost.category)).map((cost) => cost.amount));
    const other = sum(costRows.filter((cost) => !DIRECT_COSTS.includes(cost.category)).map((cost) => cost.amount));
    return {
      month,
      label: monthLabel(month),
      revenue,
      direct,
      other,
      margin: revenue > 0 ? round(((revenue - direct) / revenue) * 100) : null,
      partial: month === today.slice(0, 7),
      revenueRefs: revenueRows.map((row) => ({
        kind: "customer" as const,
        id: row.id,
        label: `${row.number} ${row.customer}`.trim(),
        amount: row.total,
      })),
      costRefs: costRows.map(costRef),
    };
  });
}

export function burn(receivables: Receivable[], costs: Cost[], today: string, cash: number | null): Burn {
  const keys = monthKeys(today).slice(0, -1).slice(-3);
  const spendByMonth = keys.map((key) => sum(costs.filter((cost) => cost.date.startsWith(key)).map((cost) => cost.amount)));
  const used = spendByMonth.filter((value) => value > 0).length;
  const collectedByMonth = keys.map((key) =>
    sum(receivables.filter((row) => row.state === "paid" && row.paidOn?.startsWith(key)).map((row) => row.total)),
  );
  const spend = used ? round(sum(spendByMonth) / used) : 0;
  const collected = round(sum(collectedByMonth) / Math.max(keys.length, 1));
  const netBurn = round(spend - collected);
  const runwayMonths = cash !== null && cash > 0 && netBurn > 0 ? round(cash / netBurn) : null;
  const note =
    used === 0
      ? "No approved costs in the last three full months yet."
      : netBurn <= 0
        ? "More came in than went out on average, so cash is not running down."
        : cash === null
          ? "Type your cash on hand to see how long it lasts."
          : cash <= 0
            ? "With no cash on hand there is no runway."
            : `At ${money(netBurn)} a month more going out than coming in, ${money(cash)} lasts about ${runwayMonths} months.`;
  return { spend, collected, netBurn, months: used, runwayMonths, note };
}

// profitability ------------------------------------------------------------------------------

export type Profit = {
  key: string;
  name: string;
  sub: string;
  revenue: number;
  cost: number;
  profit: number;
  margin: number | null;
  revenueRefs: Ref[];
  costRefs: CostRef[];
};

export function profitability(
  receivables: Receivable[],
  costs: Cost[],
): { customers: Profit[]; jobs: Profit[]; untied: number; untiedRefs: CostRef[] } {
  const billed = receivables.filter((row) => row.state !== "draft" && row.customer);
  const tied = costs.filter((cost) => cost.kind === "expense" && (cost.invoiceId || cost.contactId));
  const build = (key: string, name: string, sub: string, revenueRows: Receivable[], costRows: Cost[]): Profit => {
    const revenue = sum(revenueRows.map((row) => row.total));
    const cost = sum(costRows.map((row) => row.amount));
    return {
      key,
      name,
      sub,
      revenue,
      cost,
      profit: round(revenue - cost),
      margin: revenue > 0 ? round(((revenue - cost) / revenue) * 100) : null,
      revenueRefs: revenueRows.map((row) => ({
        kind: "customer" as const,
        id: row.id,
        label: `${row.number} ${row.title}`.trim(),
        amount: row.total,
      })),
      costRefs: costRows.map(costRef),
    };
  };
  const customers = new Map<string, Receivable[]>();
  for (const row of billed) customers.set(row.contactId ?? row.customer, [...(customers.get(row.contactId ?? row.customer) ?? []), row]);
  const byCustomer = [...customers].map(([key, rows]) =>
    build(
      key,
      rows[0].customer,
      `${rows.length} invoice${rows.length === 1 ? "" : "s"}`,
      rows,
      tied.filter((cost) => cost.contactId && cost.contactId === rows[0].contactId),
    ),
  );
  const jobIds = new Set(tied.map((cost) => cost.invoiceId).filter(Boolean));
  const jobs = billed
    .filter((row) => jobIds.has(row.id))
    .map((row) =>
      build(
        row.id,
        `${row.number} ${row.title}`.trim(),
        row.customer,
        [row],
        tied.filter((cost) => cost.invoiceId === row.id),
      ),
    );
  const untiedCosts = costs.filter((cost) => !(cost.kind === "expense" && (cost.invoiceId || cost.contactId)));
  return {
    customers: byCustomer.sort((a, b) => b.profit - a.profit),
    jobs: jobs.sort((a, b) => b.profit - a.profit),
    untied: sum(untiedCosts.map((cost) => cost.amount)),
    untiedRefs: untiedCosts.map(costRef),
  };
}

// compliance -------------------------------------------------------------------------------------

export type ComplianceState = "done" | "overdue" | "soon" | "later";
export const complianceState = (item: ComplianceItem, today: string): ComplianceState =>
  item.done ? "done" : item.dueOn < today ? "overdue" : daysBetween(today, item.dueOn) <= 30 ? "soon" : "later";
export const daysUntil = (item: ComplianceItem, today: string) => daysBetween(today, item.dueOn);

// what-if scenarios --------------------------------------------------------------------------------

export type Scenario = {
  hire?: { monthlyCost: number; startWeek: number };
  price?: { pct: number; startWeek: number };
  loan?: { amount: number; annualRatePct: number; months: number; startWeek: number };
};
export type ScenarioLine = { week: number; label: string; amount: number; direction: "in" | "out" };
export type ScenarioWeek = { index: number; inflow: number; outflow: number; net: number; running: number | null };
export type ScenarioResult = {
  weeks: ScenarioWeek[];
  lines: ScenarioLine[];
  net: number;
  lowest: { week: number; amount: number } | null;
  notes: string[];
};

const WEEKS_PER_MONTH = 52 / 12;

export function monthlyPayment(amount: number, annualRatePct: number, months: number): number {
  const rate = annualRatePct / 100 / 12;
  if (months <= 0) return 0;
  return round(rate === 0 ? amount / months : (amount * rate) / (1 - (1 + rate) ** -months));
}

/** Adds the scenario to the forecast you already have. Each added line says what it is and why. */
export function applyScenario(base: Forecast, scenario: Scenario, avgMonthlyRevenue: number, opening: number | null): ScenarioResult {
  const lines: ScenarioLine[] = [];
  const notes: string[] = [];
  const { hire, price, loan } = scenario;
  if (hire && hire.monthlyCost > 0) {
    const weekly = round((hire.monthlyCost * 12) / 52);
    for (let week = Math.max(0, hire.startWeek); week < base.weeks.length; week += 1)
      lines.push({ week, label: "New hire", amount: weekly, direction: "out" });
    notes.push(
      `Hire: ${money(hire.monthlyCost)} a month in total pay and costs, spread evenly by week from week ${hire.startWeek + 1}. It adds no new work in this model.`,
    );
  }
  if (price && price.pct !== 0) {
    const weekly = round(((avgMonthlyRevenue * price.pct) / 100 / WEEKS_PER_MONTH) * 1);
    for (let week = Math.max(0, price.startWeek) + 2; week < base.weeks.length; week += 1)
      lines.push({
        week,
        label: `Price ${price.pct > 0 ? "rise" : "cut"} of ${Math.abs(price.pct)}%`,
        amount: Math.abs(weekly),
        direction: weekly >= 0 ? "in" : "out",
      });
    notes.push(
      `Price: ${Math.abs(price.pct)}% ${price.pct > 0 ? "more" : "less"} on about ${money(avgMonthlyRevenue)} invoiced a month (the last three full months), paid about two weeks after it is billed. It assumes you keep the same amount of work. A higher price can lose customers; that is not modeled.`,
    );
  }
  if (loan && loan.amount > 0 && loan.months > 0) {
    const payment = monthlyPayment(loan.amount, loan.annualRatePct, loan.months);
    lines.push({ week: Math.max(0, loan.startWeek), label: "Loan received", amount: loan.amount, direction: "in" });
    for (let step = 1; step <= loan.months; step += 1) {
      const week = Math.max(0, loan.startWeek) + Math.round(step * WEEKS_PER_MONTH);
      if (week < base.weeks.length)
        lines.push({ week, label: `Loan payment ${step} of ${loan.months}`, amount: payment, direction: "out" });
    }
    notes.push(
      `Loan: ${money(loan.amount)} received in week ${loan.startWeek + 1}, repaid at ${money(payment)} a month over ${loan.months} months at ${loan.annualRatePct}% a year. Fees and the lender's real terms are not included.`,
    );
  }
  let running = opening;
  let lowest: ScenarioResult["lowest"] = null;
  const weeks = base.weeks.map((week): ScenarioWeek => {
    const mine = lines.filter((line) => line.week === week.index);
    const inflow = round(week.inflow + sum(mine.filter((line) => line.direction === "in").map((line) => line.amount)));
    const outflow = round(week.outflow + sum(mine.filter((line) => line.direction === "out").map((line) => line.amount)));
    const net = round(inflow - outflow);
    if (running !== null) {
      running = round(running + net);
      if (!lowest || running < lowest.amount) lowest = { week: week.index, amount: running };
    }
    return { index: week.index, inflow, outflow, net, running };
  });
  return { weeks, lines, net: sum(weeks.map((week) => week.net)), lowest, notes };
}

export function averageMonthlyRevenue(receivables: Receivable[], today: string): number {
  const keys = monthKeys(today).slice(0, -1).slice(-3);
  return round(
    sum(
      keys.map((key) => sum(receivables.filter((row) => row.state !== "draft" && row.issuedOn?.startsWith(key)).map((row) => row.total))),
    ) / 3,
  );
}

export const soonCutoff = (today: string) => addDays(today, 30);

// early-pay discounts ----------------------------------------------------------------------

export type DiscountOffer = {
  id: string;
  supplier: string;
  number: string;
  amount: number;
  pct: number;
  deadline: string;
  daysLeft: number;
  saving: number;
  annualized: number | null;
  hold: string | null;
};

/** Open bills with early-pay terms. The deadline counts from the day the bill was received. A flagged bill is shown but held for review. */
export function discountOffers(payables: Payable[], today: string): { offers: DiscountOffer[]; missed: number; potential: number } {
  const offers: DiscountOffer[] = [];
  let missed = 0;
  for (const bill of payables) {
    if (bill.state === "paid" || bill.discountPct <= 0 || bill.discountDays <= 0 || !bill.receivedOn || bill.amount <= 0) continue;
    const deadline = addDays(bill.receivedOn, bill.discountDays);
    if (deadline < today) {
      missed += 1;
      continue;
    }
    const gap = bill.dueOn ? daysBetween(deadline, bill.dueOn) : 0;
    const hold = bill.flags[0]
      ? `Review the ${bill.flags[0].label.toLowerCase()} first.`
      : bill.state === "blocked"
        ? "This bill is blocked."
        : null;
    offers.push({
      id: bill.id,
      supplier: bill.supplier,
      number: bill.number,
      amount: bill.amount,
      pct: bill.discountPct,
      deadline,
      daysLeft: daysBetween(today, deadline),
      saving: round((bill.amount * bill.discountPct) / 100),
      annualized: gap > 0 ? Math.round((bill.discountPct / (100 - bill.discountPct)) * (365 / gap) * 100) : null,
      hold,
    });
  }
  offers.sort((a, b) => a.deadline.localeCompare(b.deadline));
  return { offers, missed, potential: sum(offers.filter((offer) => !offer.hold).map((offer) => offer.saving)) };
}
