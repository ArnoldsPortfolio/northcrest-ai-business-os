"use client";

import { Button } from "@/components/ui/button";
import { useState } from "react";
import { type BudgetLine, type BudgetView, CATEGORIES, money } from "../finance";
import { FIELD } from "../format";
import type { BillingPort } from "../ports";
import type { Budget } from "../types";
import { CostRefs } from "./CostRefs";
import { Collapse, ErrorLine, useAction } from "./bits";

const STATUS = { over: "Over budget", near: "Near the limit", ok: "On track" } as const;

export function BudgetPanel({
  view,
  budgets,
  port,
  onSaved,
  onExpense,
  onBill,
}: {
  view: BudgetView;
  budgets: Budget[];
  port: BillingPort;
  onSaved: (message: string) => void;
  onExpense: (id: string) => void;
  onBill: (id: string) => void;
}) {
  return (
    <section aria-label="Budgets">
      <h2 className="mb-1 text-sm font-medium">Budget vs actual · {view.month}</h2>
      <p className="mb-2 text-xs text-muted">
        Counts approved expenses and supplier bills received this month. An alert shows when a category passes the level you set.
      </p>
      {view.lines.length === 0 ? (
        <p className="rounded-2xl border border-line px-4 py-3 text-sm text-muted">
          No budgets yet. Set one below to get an alert before a category runs over.
        </p>
      ) : (
        <ul className="divide-y divide-line rounded-2xl border border-line">
          {view.lines.map((line) => (
            <Line key={line.category} line={line} onExpense={onExpense} onBill={onBill} />
          ))}
        </ul>
      )}
      {view.unbudgeted.length ? (
        <p className="mt-1 text-xs text-muted">
          No budget set for: {view.unbudgeted.map((item) => `${item.category} (${money(item.spent)})`).join(", ")}.
        </p>
      ) : null}
      <div className="mt-3">
        <Editor budgets={budgets} port={port} onSaved={onSaved} />
      </div>
    </section>
  );
}

function Line({ line, onExpense, onBill }: { line: BudgetLine; onExpense: (id: string) => void; onBill: (id: string) => void }) {
  return (
    <li className="px-4 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-sm font-medium">{line.category}</span>
        <span
          className={`rounded-full border px-2 py-0.5 text-[11px] ${line.status === "over" ? "border-accent bg-accent-strong text-white" : line.status === "near" ? "border-dashed border-accent" : "border-line text-muted"}`}
        >
          {STATUS[line.status]}
        </span>
      </div>
      <div
        role="progressbar"
        aria-label={`${line.category} spent`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.min(line.pct, 100)}
        className="my-2 h-2 overflow-hidden rounded-full border border-line"
      >
        <div className="h-full bg-ink" style={{ width: `${Math.min(line.pct, 100)}%` }} />
      </div>
      <p className="text-xs text-muted">{line.why}</p>
      <details className="mt-1 text-xs text-muted">
        <summary className="min-h-8 cursor-pointer py-1">Records behind this</summary>
        <CostRefs refs={line.refs} onExpense={onExpense} onBill={onBill} />
      </details>
    </li>
  );
}

function Editor({ budgets, port, onSaved }: { budgets: Budget[]; port: BillingPort; onSaved: (message: string) => void }) {
  const { pending, error, run } = useAction();
  const start = () =>
    Object.fromEntries(
      CATEGORIES.map((category) => [
        category,
        {
          amount: String(budgets.find((item) => item.category === category)?.monthlyAmount ?? ""),
          alert: String(budgets.find((item) => item.category === category)?.alertAtPct ?? 80),
        },
      ]),
    );
  const [rows, setRows] = useState(start);
  async function save() {
    const items: Budget[] = CATEGORIES.filter((category) => Number(rows[category].amount) > 0).map((category) => ({
      category,
      monthlyAmount: Number(rows[category].amount),
      alertAtPct: Number(rows[category].alert),
    }));
    const result = await run(() => port.saveBudgets(items));
    if (result) onSaved(result.message);
  }
  return (
    <Collapse label="Set monthly budgets">
      <p className="text-xs text-muted">
        Leave a category empty for no budget. Only an owner can change budgets, and each change is kept in the audit history.
      </p>
      <div className="space-y-2">
        {CATEGORIES.map((category) => (
          <div key={category} className="grid grid-cols-[1fr_6.5rem_5rem] items-end gap-2">
            <span className="pb-2 text-sm">{category}</span>
            <label className="text-xs text-muted">
              <span className="sr-only">{category} monthly budget</span>
              <input
                className={FIELD}
                type="number"
                min="0"
                step="10"
                placeholder="Per month"
                value={rows[category].amount}
                onChange={(event) => setRows({ ...rows, [category]: { ...rows[category], amount: event.target.value } })}
              />
            </label>
            <label className="text-xs text-muted">
              <span className="sr-only">{category} alert at percent</span>
              <input
                className={FIELD}
                type="number"
                min="50"
                max="100"
                step="5"
                value={rows[category].alert}
                onChange={(event) => setRows({ ...rows, [category]: { ...rows[category], alert: event.target.value } })}
              />
            </label>
          </div>
        ))}
      </div>
      <p className="text-xs text-muted">The last box is the alert level in percent of the budget.</p>
      <Button type="button" size="sm" disabled={pending} onClick={save}>
        {pending ? "Saving" : "Save budgets"}
      </Button>
      <ErrorLine text={error} />
    </Collapse>
  );
}
