import type { Payable, PayableFilter, Receivable, ReceivableFilter } from "./types";

export type SortKey = "due" | "amount" | "name" | "status";
export type SortDir = "asc" | "desc";

export const RECEIVABLE_FILTERS: { id: ReceivableFilter; label: string }[] = [
  { id: "open", label: "Open" },
  { id: "overdue", label: "Overdue" },
  { id: "due_soon", label: "Due soon" },
  { id: "attention", label: "Needs attention" },
  { id: "draft", label: "Draft" },
  { id: "sent", label: "Sent" },
  { id: "viewed", label: "Viewed" },
  { id: "partially_paid", label: "Partially paid" },
  { id: "disputed", label: "Disputed" },
  { id: "paid", label: "Paid" },
  { id: "all", label: "All" },
];

export const PAYABLE_FILTERS: { id: PayableFilter; label: string }[] = [
  { id: "open", label: "Unpaid" },
  { id: "due_soon", label: "Due soon" },
  { id: "overdue", label: "Overdue" },
  { id: "attention", label: "Needs attention" },
  { id: "received", label: "Received" },
  { id: "awaiting_approval", label: "Awaiting approval" },
  { id: "scheduled", label: "Scheduled" },
  { id: "blocked", label: "Blocked" },
  { id: "paid", label: "Paid" },
  { id: "all", label: "All" },
];

export function matchesReceivable(row: Receivable, filter: ReceivableFilter): boolean {
  if (filter === "all") return true;
  if (filter === "open") return row.state !== "draft" && row.state !== "paid";
  if (filter === "due_soon") return row.dueSoon;
  if (filter === "attention") return row.flags.length > 0;
  // "Overdue" means a past due date on any unpaid sent invoice, including a disputed one.
  if (filter === "overdue") return row.daysOverdue > 0;
  return row.state === filter;
}

export function matchesPayable(row: Payable, filter: PayableFilter): boolean {
  if (filter === "all") return true;
  if (filter === "open") return row.state !== "paid";
  if (filter === "due_soon") return row.dueSoon;
  if (filter === "attention") return row.flags.length > 0;
  if (filter === "overdue") return row.daysOverdue > 0;
  return row.status === filter || row.state === filter;
}

const compare = (a: string | number | null, b: string | number | null) => {
  if (a === b) return 0;
  if (a === null) return 1;
  if (b === null) return -1;
  return a < b ? -1 : 1;
};

export function sortReceivables(rows: Receivable[], key: SortKey, dir: SortDir): Receivable[] {
  const pick = (row: Receivable) =>
    key === "due" ? row.dueOn : key === "amount" ? row.balance : key === "name" ? row.customer.toLowerCase() : row.state;
  const sorted = [...rows].sort((a, b) => compare(pick(a), pick(b)));
  return dir === "desc" ? sorted.reverse() : sorted;
}

export function sortPayables(rows: Payable[], key: SortKey, dir: SortDir): Payable[] {
  const pick = (row: Payable) =>
    key === "due"
      ? (row.scheduledFor ?? row.dueOn)
      : key === "amount"
        ? row.amount
        : key === "name"
          ? row.supplier.toLowerCase()
          : row.state;
  const sorted = [...rows].sort((a, b) => compare(pick(a), pick(b)));
  return dir === "desc" ? sorted.reverse() : sorted;
}
