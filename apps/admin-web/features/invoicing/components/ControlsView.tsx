"use client";

import { useState } from "react";
import { usd } from "../format";
import type { AuditItem, Automations } from "../types";

type Show = "all" | "people" | "automatic";

export function ControlsView({
  automations,
  audit,
  onOpen,
  onOpenExpense,
}: {
  automations: Automations;
  audit: AuditItem[];
  onOpen: (kind: "customer" | "supplier", id: string) => void;
  onOpenExpense: (id: string) => void;
}) {
  const [show, setShow] = useState<Show>("all");
  const { settings, people } = automations;
  const name = (id: string | null) => people.find((person) => person.id === id)?.fullName ?? "Not chosen";
  const rows = audit.filter((item) => (show === "all" ? true : show === "automatic" ? item.automated : !item.automated));
  const on = (flag: boolean) => (flag ? "On" : "Off");

  return (
    <section aria-label="Controls" className="space-y-6">
      <div>
        <h2 className="mb-2 text-sm font-medium">Who can approve and pay</h2>
        <dl className="divide-y divide-line rounded-2xl border border-line text-sm">
          <Row
            label="Supplier bills go to"
            value={
              settings.routing.on
                ? name(settings.routing.approverUserId)
                : "Routing is off. Someone must send each bill for approval by hand."
            }
          />
          <Row
            label={`Bills of ${usd(settings.routing.largeAmount)} or more go to`}
            value={settings.routing.on ? name(settings.routing.largeApproverUserId) : "Routing is off"}
          />
          <Row label="Who can approve a bill" value="The person it is routed to, or an owner. Nobody else." />
          <Row label="Marking a bill paid" value="A person, every time. No automation pays a bill." />
          <Row
            label="Expenses"
            value="An owner can approve any expense. Anyone else can approve one under $500 that they did not submit. A rejection needs a written reason."
          />
          <Row label="Budgets" value="Only an owner can set or change a budget. Each change is recorded below." />
          <Row
            label="Bank lines"
            value="A line is matched on its own only when exactly one open record has the same amount. A match is evidence and never marks an invoice paid. Every match, unmatch and ignore is recorded below."
          />
          <Row label="Flagged bills" value="Cannot be approved, scheduled or paid until a person writes down the decision." />
        </dl>
      </div>

      <div>
        <h2 className="mb-2 text-sm font-medium">Automations that touch money records</h2>
        <dl className="divide-y divide-line rounded-2xl border border-line text-sm">
          <Row
            label="Payment reconciliation"
            value={`${on(settings.reconcile.on)}. ${settings.reconcile.on ? "Applies a payment only when exactly one open invoice has that balance." : "Every incoming payment waits for a person."}`}
          />
          <Row label="Customer reminders" value={`${on(settings.reminders.on)}. Stop as soon as a payment is recorded.`} />
          <Row label="Recurring invoices" value={`${on(settings.recurring.on)}. New ones start as drafts.`} />
        </dl>
        <p className="mt-1 text-xs text-muted">Change these on the Automations tab. Anything you switch on is recorded below.</p>
      </div>

      <div>
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-medium">Audit history</h2>
          <div role="group" aria-label="Who did it" className="flex gap-1.5">
            {(["all", "people", "automatic"] as const).map((item) => (
              <button
                key={item}
                type="button"
                aria-pressed={show === item}
                onClick={() => setShow(item)}
                className={`min-h-9 rounded-full border px-3 text-xs ${show === item ? "border-accent bg-accent-strong text-white" : "border-line text-muted hover:text-ink"}`}
              >
                {item === "all" ? "Everything" : item === "people" ? "By people" : "Automatic"}
              </button>
            ))}
          </div>
        </div>
        {rows.length === 0 ? (
          <p className="rounded-2xl border border-line px-4 py-3 text-sm text-muted">Nothing recorded yet.</p>
        ) : (
          <ol className="divide-y divide-line rounded-2xl border border-line">
            {rows.map((item, index) => (
              <li key={`${item.subjectId}-${item.createdAt}-${index}`} className="px-4 py-2.5">
                <p className="text-sm">
                  <span className="font-medium">{item.event}</span>
                  <span className="text-muted">
                    {" "}
                    · {item.automated ? "Automatic" : (item.actor ?? "A person")} · {item.createdAt.slice(0, 16).replace("T", " ")}
                  </span>
                </p>
                {item.kind === "budget" || item.kind === "compliance" || item.kind === "bank" ? (
                  <p className="text-xs text-muted">
                    {item.kind === "budget" ? "Budget" : item.kind === "bank" ? "Bank line" : "Compliance date"} · {item.who}
                  </p>
                ) : (
                  <button
                    type="button"
                    className="min-h-8 text-left text-xs text-muted underline-offset-2 hover:underline"
                    onClick={() =>
                      item.kind === "customer" || item.kind === "supplier"
                        ? onOpen(item.kind, item.subjectId)
                        : onOpenExpense(item.subjectId)
                    }
                  >
                    {item.kind === "customer" ? "Customer invoice" : item.kind === "supplier" ? "Supplier bill" : "Expense"} {item.number}{" "}
                    {item.who ? `· ${item.who}` : ""}
                  </button>
                )}
                {item.detail ? <p className="text-xs text-muted">{item.detail}</p> : null}
              </li>
            ))}
          </ol>
        )}
      </div>
    </section>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-0.5 px-4 py-2.5 sm:flex-row sm:justify-between sm:gap-4">
      <dt className="text-muted">{label}</dt>
      <dd className="sm:max-w-[60%] sm:text-right">{value}</dd>
    </div>
  );
}
