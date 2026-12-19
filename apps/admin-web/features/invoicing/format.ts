import type { Flag, PayableState, ReceivableState } from "./types";

export const usd = (value: number) =>
  value.toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: value % 1 === 0 ? 0 : 2 });

export function shortDate(iso: string | null | undefined): string {
  if (!iso) return "No date";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
}

export function range(from: string, to: string): string {
  return `${shortDate(from)} – ${shortDate(to)}`;
}

export function dueText(dueOn: string | null, today: string, daysOverdue: number): string {
  if (!dueOn) return "No due date";
  if (daysOverdue > 0) return `${daysOverdue} day${daysOverdue === 1 ? "" : "s"} overdue`;
  const days = Math.round((Date.parse(dueOn) - Date.parse(today)) / 86_400_000);
  if (days === 0) return "Due today";
  return days === 1 ? "Due tomorrow" : `Due in ${days} days`;
}

export const RECEIVABLE_LABEL: Record<ReceivableState, string> = {
  draft: "Draft",
  sent: "Sent",
  viewed: "Viewed",
  partially_paid: "Partially paid",
  paid: "Paid",
  overdue: "Overdue",
  disputed: "Disputed",
};

export const PAYABLE_LABEL: Record<PayableState, string> = {
  received: "Received",
  awaiting_approval: "Awaiting approval",
  scheduled: "Scheduled",
  paid: "Paid",
  overdue: "Overdue",
  blocked: "Blocked",
};

export const FLAG_LABEL: Record<string, string> = {
  dispute: "Dispute",
  failed_payment: "Failed payment",
  missing_info: "Missing information",
  approval_hold: "Approval hold",
  duplicate: "Possible duplicate",
  mismatch: "Mismatch",
  blocked: "Blocked",
  unmatched_payment: "Unmatched payment",
};

export function flagSummary(flags: Flag[]): string {
  return flags.map((flag) => flag.label).join(", ");
}

export const FIELD = "mt-1 w-full min-h-9 rounded-xl border border-line bg-[var(--card)] px-3 py-2 text-sm";
