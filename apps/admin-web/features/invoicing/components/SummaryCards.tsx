"use client";

import { range, usd } from "../format";
import type { Cards, PayableFilter, ReceivableFilter, Section } from "../types";

type Open = (section: Section, filter?: ReceivableFilter | PayableFilter) => void;

export function SummaryCards({ cards, onOpen }: { cards: Cards; onOpen: Open }) {
  const { outstanding, overdue, dueSoon, payablesDue, needsAttention } = cards;
  const paidShare = outstanding.invoiced > 0 ? Math.round((outstanding.paid / outstanding.invoiced) * 100) : 0;
  return (
    <section aria-label="Summary" className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-5">
      <Card
        label="Outstanding receivables"
        value={usd(outstanding.amount)}
        sub={`${outstanding.count} unpaid invoices`}
        onClick={() => onOpen("customers", "open")}
      >
        <div className="mt-2" aria-hidden>
          <div className="flex h-1.5 overflow-hidden rounded-full border border-ink/30">
            <span className="bg-ink" style={{ width: `${paidShare}%` }} />
          </div>
        </div>
        <p className="mt-1 text-xs text-muted">
          {usd(outstanding.invoiced)} invoiced · {usd(outstanding.paid)} already paid
        </p>
      </Card>
      <Card
        label="Overdue receivables"
        value={usd(overdue.amount)}
        sub={`${overdue.count} past due${overdue.oldestDays ? ` · oldest ${overdue.oldestDays} days` : ""}`}
        onClick={() => onOpen("customers", "overdue")}
        strong={overdue.count > 0}
      />
      <Card
        label="Due soon"
        value={usd(dueSoon.amount)}
        sub={`${dueSoon.count} invoices`}
        detail={`Due ${range(dueSoon.from, dueSoon.to)}`}
        onClick={() => onOpen("customers", "due_soon")}
      />
      <Card
        label="Payables due"
        value={usd(payablesDue.amount)}
        sub={`${payablesDue.count} supplier invoices`}
        detail={
          payablesDue.overdueAmount > 0
            ? `${usd(payablesDue.overdueAmount)} already overdue`
            : `Due by ${range(payablesDue.to, payablesDue.to)}`
        }
        onClick={() => onOpen("suppliers", "due_soon")}
      />
      <Card
        label="Needs attention"
        value={String(needsAttention.count)}
        sub={needsAttention.count === 1 ? "invoice" : "invoices"}
        detail={reasonText(needsAttention.reasons)}
        onClick={() => onOpen("review")}
        strong={needsAttention.count > 0}
      />
    </section>
  );
}

function reasonText(reasons: Record<string, number>): string {
  const names: Record<string, string> = {
    dispute: "dispute",
    failed_payment: "failed payment",
    missing_info: "missing info",
    approval_hold: "approval hold",
    duplicate: "duplicate",
    mismatch: "mismatch",
    blocked: "blocked",
  };
  const parts = Object.entries(reasons).map(([key, count]) => `${count} ${names[key] ?? key}`);
  return parts.length ? parts.join(" · ") : "Nothing waiting";
}

function Card({
  label,
  value,
  sub,
  detail,
  onClick,
  strong,
  children,
}: {
  label: string;
  value: string;
  sub: string;
  detail?: string;
  onClick: () => void;
  strong?: boolean;
  children?: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={`${label}: ${value}, ${sub}. Open the list.`}
      className={`raised flex flex-col items-start justify-start rounded-2xl p-4 text-left transition-transform hover:-translate-y-px ${strong ? "ring-1 ring-ink/40" : ""}`}
    >
      <span className="block text-xs text-muted">{label}</span>
      <span className="display mt-1 block text-2xl leading-tight">{value}</span>
      <span className="block text-xs text-muted">{sub}</span>
      {detail ? <span className="mt-1 block text-xs">{detail}</span> : null}
      {children}
    </button>
  );
}
