"use client";

import { Button } from "@/components/ui/button";
import { useState } from "react";
import { complianceState, daysUntil } from "../finance";
import { FIELD, shortDate, usd } from "../format";
import type { Close, Go } from "../insights";
import type { ComplianceInput, ComplianceItem, ComplianceKind } from "../types";
import { Collapse, ErrorLine, useAction } from "./bits";

export function CloseView({
  close,
  onGo,
  compliance,
  today,
  onAdd,
  onToggle,
}: {
  close: Close;
  onGo: (go: Go) => void;
  compliance: ComplianceItem[];
  today: string;
  onAdd: (input: ComplianceInput) => Promise<unknown>;
  onToggle: (id: string, done: boolean) => Promise<unknown>;
}) {
  const total = close.tasks.length;
  return (
    <section aria-label="Month-end close" className="space-y-4">
      <div>
        <h2 className="text-sm font-medium">Month-end checklist</h2>
        <p className="text-xs text-muted">
          Each task is checked off by the records themselves: it is done when nothing is left to fix. Last full month: {close.month}.
        </p>
      </div>
      <div
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={close.done}
        aria-label="Tasks done"
        className="h-2 overflow-hidden rounded-full border border-line"
      >
        <div className="h-full bg-ink" style={{ width: `${(close.done / Math.max(total, 1)) * 100}%` }} />
      </div>
      <p className="text-xs text-muted">
        {close.done} of {total} done
      </p>
      <ul className="divide-y divide-line rounded-2xl border border-line">
        {close.tasks.map((task) => (
          <li key={task.key} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
            <span
              aria-hidden
              className={`flex size-5 shrink-0 items-center justify-center rounded-full border text-[11px] ${task.done ? "border-accent bg-accent-strong text-white" : "border-line"}`}
            >
              {task.done ? "✓" : ""}
            </span>
            <div className="min-w-0 flex-1">
              <p className={`text-sm font-medium ${task.done ? "text-muted line-through" : ""}`}>
                {task.label}
                <span className="sr-only">{task.done ? " (done)" : " (open)"}</span>
              </p>
              <p className="text-xs text-muted">
                {task.done
                  ? "Nothing left."
                  : `${task.count} item${task.count === 1 ? "" : "s"} · ${usd(task.amount)} · Owner: ${task.owner}. ${task.why}`}
              </p>
            </div>
            {task.done ? null : (
              <Button type="button" size="sm" variant="outline" onClick={() => onGo(task.go)}>
                Open
              </Button>
            )}
          </li>
        ))}
      </ul>
      <div>
        <h3 className="mb-2 text-sm font-medium">Changes worth a second look</h3>
        {close.variances.length === 0 ? (
          <p className="rounded-2xl border border-line px-4 py-3 text-sm text-muted">No month-to-month change over 25% and $500.</p>
        ) : (
          <ul className="space-y-2">
            {close.variances.map((variance) => (
              <li key={variance.label} className="rounded-2xl border border-dashed border-line px-4 py-3 text-sm">
                {variance.text}
              </li>
            ))}
          </ul>
        )}
      </div>
      <Compliance items={compliance} today={today} onAdd={onAdd} onToggle={onToggle} />
      <p className="text-xs text-muted">Payroll, tax preparation and bank reconciliation steps join this list when those are connected.</p>
    </section>
  );
}

const STATE_LABEL = { done: "Done", overdue: "Overdue", soon: "Due soon", later: "Later" } as const;
const KINDS: { id: ComplianceKind; label: string }[] = [
  { id: "tax", label: "Tax" },
  { id: "license", label: "License" },
  { id: "insurance", label: "Insurance" },
  { id: "other", label: "Other" },
];

function Compliance({
  items,
  today,
  onAdd,
  onToggle,
}: {
  items: ComplianceItem[];
  today: string;
  onAdd: (input: ComplianceInput) => Promise<unknown>;
  onToggle: (id: string, done: boolean) => Promise<unknown>;
}) {
  const { pending, error, run } = useAction();
  const [title, setTitle] = useState("");
  const [kind, setKind] = useState<ComplianceKind>("tax");
  const [due, setDue] = useState("");
  const [note, setNote] = useState("");
  async function add(event: React.FormEvent) {
    event.preventDefault();
    const ok = await run(() => onAdd({ title, kind, dueOn: due, note: note || undefined }));
    if (ok !== null) {
      setTitle("");
      setDue("");
      setNote("");
    }
  }
  return (
    <section aria-label="Tax and compliance dates" className="space-y-2">
      <h3 className="text-sm font-medium">Tax and compliance dates</h3>
      <p className="text-xs text-muted">
        You enter the date. These reminders do not know your tax rules, so confirm every date and amount with your accountant.
      </p>
      {items.length === 0 ? (
        <p className="rounded-2xl border border-line px-4 py-3 text-sm text-muted">No dates yet.</p>
      ) : (
        <ul className="divide-y divide-line rounded-2xl border border-line">
          {items.map((item) => {
            const state = complianceState(item, today);
            const days = daysUntil(item, today);
            return (
              <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                <div className="min-w-0 flex-1">
                  <p className={`text-sm font-medium ${item.done ? "text-muted line-through" : ""}`}>
                    {item.title}
                    <span className="ml-2 rounded-full border border-line px-2 py-0.5 text-[10px] font-normal text-muted">
                      {KINDS.find((entry) => entry.id === item.kind)?.label}
                    </span>
                  </p>
                  <p className="text-xs text-muted">
                    <span className={state === "overdue" ? "font-semibold text-ink" : ""}>
                      {STATE_LABEL[state]} · {shortDate(item.dueOn)}
                      {state === "overdue" ? ` · ${Math.abs(days)} days ago` : state === "soon" ? ` · in ${days} days` : ""}
                    </span>
                    {item.note ? ` · ${item.note}` : ""}
                  </p>
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="min-h-11 lg:min-h-0"
                  disabled={pending}
                  onClick={() => run(() => onToggle(item.id, !item.done))}
                >
                  {item.done ? "Reopen" : "Mark done"}
                </Button>
              </li>
            );
          })}
        </ul>
      )}
      <Collapse label="Add a date">
        <form onSubmit={add} className="space-y-2">
          <label className="block text-xs text-muted">
            What is due
            <input className={FIELD} value={title} onChange={(event) => setTitle(event.target.value)} required />
          </label>
          <div className="grid grid-cols-2 gap-2">
            <label className="text-xs text-muted">
              Type
              <select className={FIELD} value={kind} onChange={(event) => setKind(event.target.value as ComplianceKind)}>
                {KINDS.map((entry) => (
                  <option key={entry.id} value={entry.id}>
                    {entry.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-xs text-muted">
              Due date
              <input className={FIELD} type="date" value={due} onChange={(event) => setDue(event.target.value)} required />
            </label>
          </div>
          <label className="block text-xs text-muted">
            Note (optional)
            <input className={FIELD} value={note} onChange={(event) => setNote(event.target.value)} />
          </label>
          <Button type="submit" size="sm" disabled={pending}>
            Add date
          </Button>
        </form>
      </Collapse>
      <ErrorLine text={error} />
    </section>
  );
}
