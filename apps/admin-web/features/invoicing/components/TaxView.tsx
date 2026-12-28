"use client";

import { Button } from "@/components/ui/button";
import { useState } from "react";
import { money } from "../finance";
import { FIELD, shortDate } from "../format";
import { type TaxYear, VENDOR_WATCH_OVER, setAside, taxCsv } from "../tax";
import type { ComplianceItem } from "../types";
import { CostRefs } from "./CostRefs";

type Open = (kind: "customer" | "supplier", id: string) => void;

export function TaxView({
  years,
  dates,
  onOpen,
  onExpense,
  onBill,
  onGoClose,
}: {
  years: TaxYear[];
  dates: ComplianceItem[];
  onOpen: Open;
  onExpense: (id: string) => void;
  onBill: (id: string) => void;
  onGoClose: () => void;
}) {
  const [year, setYear] = useState(years[0]?.year ?? "");
  const [rate, setRate] = useState("");
  const tax = years.find((item) => item.year === year) ?? years[0];
  if (!tax) return null;
  const typed = rate.trim() === "" ? null : Number(rate);
  const reserve = setAside(tax.profit, typed);
  const watch = tax.vendors.filter((row) => row.over);

  function download() {
    const blob = new Blob([taxCsv(tax)], { type: "text/csv" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `tax-prep-${tax.year}.csv`;
    link.click();
    URL.revokeObjectURL(link.href);
  }

  return (
    <div className="space-y-8">
      <section aria-label="Tax preparation">
        <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-medium">Tax preparation</h2>
          <div role="group" aria-label="Year" className="flex gap-1.5">
            {years.map((item) => (
              <button
                key={item.year}
                type="button"
                aria-pressed={item.year === tax.year}
                onClick={() => setYear(item.year)}
                className={`min-h-9 rounded-full border px-3 text-xs ${item.year === tax.year ? "border-accent bg-accent-strong text-white" : "border-line text-muted hover:text-ink"}`}
              >
                {item.year}
              </button>
            ))}
          </div>
        </div>
        <p className="mb-3 text-xs text-muted">
          This organizes the figures for your accountant. It does not file anything and it is not tax advice. Revenue counts when an invoice
          is fully paid. Costs are approved expenses and supplier bills.
        </p>
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-3">
          <Stat
            label="Collected"
            value={money(tax.revenue)}
            hint={`${tax.revenueRefs.length} paid invoice${tax.revenueRefs.length === 1 ? "" : "s"}`}
          />
          <Stat
            label="Costs"
            value={money(tax.costs)}
            hint={`${tax.categories.length} categor${tax.categories.length === 1 ? "y" : "ies"}`}
          />
          <Stat label="Revenue minus costs" value={money(tax.profit)} hint="Before any tax adjustments" dashed wide />
        </dl>
        {tax.partial > 0 ? (
          <p className="mt-2 text-xs text-muted">
            {money(tax.partial)} has been paid on invoices that are not fully paid yet. It is not counted until the invoice is paid.
          </p>
        ) : null}
        <details className="mt-2 text-xs text-muted">
          <summary className="min-h-8 cursor-pointer py-1">Paid invoices behind the revenue</summary>
          <ul className="space-y-0.5">
            {tax.revenueRefs.slice(0, 20).map((ref) => (
              <li key={ref.id}>
                <button
                  type="button"
                  className="min-h-8 text-left underline-offset-2 hover:underline"
                  onClick={() => onOpen(ref.kind, ref.id)}
                >
                  Invoice · {ref.label} · {money(ref.amount)}
                </button>
              </li>
            ))}
            {tax.revenueRefs.length === 0 ? <li>No paid invoices in {tax.year}.</li> : null}
          </ul>
        </details>
        <div className="mt-3 flex flex-wrap items-end gap-3">
          <label className="block max-w-xs text-xs text-muted">
            Percent to set aside (you type it)
            <input
              className={FIELD}
              inputMode="decimal"
              placeholder="Ask your accountant"
              value={rate}
              onChange={(event) => setRate(event.target.value)}
            />
          </label>
          <Button type="button" size="sm" variant="outline" onClick={download}>
            Download year-end CSV
          </Button>
        </div>
        <p className="mt-1 text-xs text-muted" role="status">
          {reserve === null
            ? "No rate is assumed. Type the percent your accountant gives you to see an amount to set aside."
            : `${typed}% of ${money(Math.max(0, tax.profit))} is ${money(reserve)} to set aside so far in ${tax.year}. An estimate, not a tax bill.`}
        </p>
      </section>

      <section aria-label="Costs by category">
        <h2 className="mb-2 text-sm font-medium">Costs by category, {tax.year}</h2>
        {tax.categories.length === 0 ? (
          <p className="rounded-2xl border border-line px-4 py-3 text-sm text-muted">No approved costs in {tax.year}.</p>
        ) : (
          <ul className="divide-y divide-line rounded-2xl border border-line">
            {tax.categories.map((row) => (
              <li key={row.category} className="px-4 py-3">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="text-sm font-medium">{row.category}</span>
                  <span className="text-sm tabular-nums">{money(row.total)}</span>
                </div>
                <details className="mt-1 text-xs text-muted">
                  <summary className="min-h-8 cursor-pointer py-1">Records behind this</summary>
                  <CostRefs refs={row.refs} onExpense={onExpense} onBill={onBill} />
                </details>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-label="Vendor watch list">
        <h2 className="mb-1 text-sm font-medium">Vendors to ask your accountant about</h2>
        <p className="mb-2 text-xs text-muted">
          Vendors paid or billed {money(VENDOR_WATCH_OVER)} or more in {tax.year}. Some may need a year-end information form from you. The
          level here is a placeholder. Confirm it, and who counts, with your accountant.
        </p>
        {watch.length === 0 ? (
          <p className="rounded-2xl border border-line px-4 py-3 text-sm text-muted">No vendor is over the level yet.</p>
        ) : (
          <ul className="divide-y divide-line rounded-2xl border border-line">
            {watch.map((row) => (
              <li key={row.vendor} className="px-4 py-3">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="text-sm font-medium">
                    {row.vendor}{" "}
                    <span className="text-xs font-normal text-muted">
                      {row.count} record{row.count === 1 ? "" : "s"}
                    </span>
                  </span>
                  <span className="text-sm tabular-nums">{money(row.total)}</span>
                </div>
                <details className="mt-1 text-xs text-muted">
                  <summary className="min-h-8 cursor-pointer py-1">Records behind this</summary>
                  <CostRefs refs={row.refs} onExpense={onExpense} onBill={onBill} />
                </details>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-label="Tax dates">
        <div className="mb-2 flex items-center justify-between gap-2">
          <h2 className="text-sm font-medium">Tax dates you entered</h2>
          <Button type="button" size="sm" variant="ghost" onClick={onGoClose}>
            Manage on Month-end
          </Button>
        </div>
        {dates.length === 0 ? (
          <p className="rounded-2xl border border-line px-4 py-3 text-sm text-muted">No tax dates yet. Add them on the Month-end tab.</p>
        ) : (
          <ul className="divide-y divide-line rounded-2xl border border-line">
            {dates.map((item) => (
              <li key={item.id} className="flex flex-wrap items-baseline justify-between gap-2 px-4 py-3 text-sm">
                <span>{item.title}</span>
                <span className="text-xs text-muted">
                  {item.done ? "Done" : `Due ${shortDate(item.dueOn)}`} · {item.note}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-label="Not covered">
        <h2 className="mb-1 text-sm font-medium">Not covered here</h2>
        <p className="text-xs text-muted">
          Payroll and payroll tax need your employees, pay rates and a payroll provider, none of which are connected. Sales tax is not
          worked out. Give your accountant the CSV above and ask what else they need.
        </p>
      </section>
    </div>
  );
}

function Stat({ label, value, hint, dashed, wide }: { label: string; value: string; hint: string; dashed?: boolean; wide?: boolean }) {
  return (
    <div className={`rounded-2xl p-4 ${wide ? "col-span-2 lg:col-span-1" : ""} ${dashed ? "border border-dashed border-ink" : "raised"}`}>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-1 text-2xl font-semibold tabular-nums">{value}</dd>
      <dd className="mt-0.5 text-xs text-muted">{hint}</dd>
    </div>
  );
}
