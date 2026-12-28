"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { type BudgetView, money } from "../finance";
import { shortDate } from "../format";
import type { BillingPort } from "../ports";
import type { Budget, Expense, ExpenseBoard } from "../types";
import { BudgetPanel } from "./BudgetPanel";
import { ErrorLine, useAction } from "./bits";

export type ExpenseFilter = "submitted" | "approved" | "rejected" | "all";
const FILTERS: { id: ExpenseFilter; label: string }[] = [
  { id: "submitted", label: "Needs approval" },
  { id: "approved", label: "Approved" },
  { id: "rejected", label: "Rejected" },
  { id: "all", label: "All" },
];

export function ExpensesView({
  board,
  budgets,
  view,
  filter,
  onFilter,
  port,
  onOpen,
  onOpenBill,
  onAdd,
  onDone,
}: {
  board: ExpenseBoard;
  budgets: Budget[];
  view: BudgetView;
  filter: ExpenseFilter;
  onFilter: (filter: ExpenseFilter) => void;
  port: BillingPort;
  onOpen: (id: string) => void;
  onOpenBill: (id: string) => void;
  onAdd: () => void;
  onDone: (message: string) => void;
}) {
  const { pending, error, run } = useAction();
  const counts = { submitted: 0, approved: 0, rejected: 0, all: board.items.length };
  for (const row of board.items) counts[row.status] += 1;
  const rows = filter === "all" ? board.items : board.items.filter((row) => row.status === filter);

  async function approve(row: Expense) {
    const result = await run(() => port.approveExpense(row.id));
    if (result) onDone(result.message);
  }

  return (
    <div className="space-y-8">
      <BudgetPanel view={view} budgets={budgets} port={port} onSaved={onDone} onExpense={onOpen} onBill={onOpenBill} />
      <section aria-label="Expenses">
        <div className="mb-3 flex items-center justify-between gap-3">
          <h2 className="text-sm font-medium">Expenses</h2>
          <Button type="button" size="sm" onClick={onAdd}>
            Add expense
          </Button>
        </div>
        <p className="mb-2 text-xs text-muted">
          An expense counts toward costs and budgets only once it is approved. An owner approves any expense; anyone else can approve one
          under {money(board.ownerOnlyOver)} that they did not submit.
        </p>
        <div
          role="group"
          aria-label="Status"
          className="-mx-1 mb-3 flex gap-1.5 overflow-x-auto px-1 pb-1 md:flex-wrap md:overflow-visible"
        >
          {FILTERS.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-pressed={filter === item.id}
              onClick={() => onFilter(item.id)}
              className={`min-h-9 shrink-0 whitespace-nowrap rounded-full border px-3 text-xs ${filter === item.id ? "border-accent bg-accent-strong text-white" : "border-line text-muted hover:text-ink"}`}
            >
              {item.label} <span className="text-muted">{counts[item.id]}</span>
            </button>
          ))}
        </div>
        <ErrorLine text={error} />
        {rows.length === 0 ? (
          <p className="rounded-2xl border border-line px-4 py-6 text-center text-sm text-muted">
            {filter === "submitted" ? "Nothing is waiting for approval." : "No expenses here."}
          </p>
        ) : (
          <ul className="divide-y divide-line rounded-2xl border border-line">
            {rows.map((row) => (
              <li key={row.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 px-4 py-3">
                <button type="button" onClick={() => onOpen(row.id)} className="min-w-0 text-left">
                  <span className="block truncate text-sm font-medium">{row.vendor}</span>
                  <span className="block truncate text-xs text-muted">
                    {row.description || row.category} · {shortDate(row.spentOn)}
                  </span>
                </button>
                <span className="text-right text-sm tabular-nums">{money(row.amount)}</span>
                <span className="col-span-2 flex flex-wrap items-center gap-2 text-xs text-muted">
                  <Badge tone={row.status === "approved" ? "good" : row.status === "rejected" ? "bad" : "warn"}>
                    {row.status === "submitted" ? "Needs approval" : row.status === "approved" ? "Approved" : "Rejected"}
                  </Badge>
                  <span>{row.category}</span>
                  {row.invoiceNumber || row.contactName ? <span>Job: {row.invoiceNumber || row.contactName}</span> : <span>No job</span>}
                  {row.ownerOnly && row.status === "submitted" ? <span>Owner only</span> : null}
                  {row.source === "receipt" ? <span>From a receipt</span> : null}
                </span>
                {row.status === "submitted" ? (
                  <span className="col-span-2 flex gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      className="min-h-11 flex-1 sm:flex-none lg:min-h-0"
                      disabled={pending}
                      onClick={() => approve(row)}
                    >
                      Approve
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      className="min-h-11 flex-1 sm:flex-none lg:min-h-0"
                      onClick={() => onOpen(row.id)}
                    >
                      Review
                    </Button>
                  </span>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
