"use client";

import { type Burn, type CostRef, type MarginMonth, type Profit, money } from "../finance";
import { FIELD, usd } from "../format";
import type { Ref } from "../insights";
import { CostRefs } from "./CostRefs";

type Open = (kind: "customer" | "supplier", id: string) => void;

export function ProfitView({
  margins,
  burn,
  profit,
  cash,
  onCash,
  onOpen,
  onExpense,
  onBill,
}: {
  margins: MarginMonth[];
  burn: Burn;
  profit: { customers: Profit[]; jobs: Profit[]; untied: number; untiedRefs: CostRef[] };
  cash: string;
  onCash: (value: string) => void;
  onOpen: Open;
  onExpense: (id: string) => void;
  onBill: (id: string) => void;
}) {
  const last = margins[margins.length - 2];
  const now = margins[margins.length - 1];
  const top = Math.max(1, ...margins.map((month) => month.revenue));
  return (
    <div className="space-y-8">
      <section aria-label="Margin, burn and runway">
        <h2 className="mb-1 text-sm font-medium">Margin, burn and runway</h2>
        <p className="mb-3 text-xs text-muted">
          Revenue is what you invoiced. Costs are approved expenses plus supplier bills, by the month spent or received. Direct costs are
          materials, fuel and vehicles, and subcontractors.
        </p>
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat
            label={`Gross margin · ${last.label}`}
            value={last.margin === null ? "No invoices" : `${last.margin}%`}
            hint={`${money(last.revenue)} invoiced, ${money(last.direct)} direct costs`}
          />
          <Stat
            label={`Gross margin · ${now.label} so far`}
            value={now.margin === null ? "No invoices" : `${now.margin}%`}
            hint={`${money(now.revenue)} invoiced, ${money(now.direct)} direct costs`}
            dashed
          />
          <Stat
            label="Monthly spending (burn)"
            value={money(burn.spend)}
            hint={burn.months ? `Average of ${burn.months} full month${burn.months === 1 ? "" : "s"}` : "No costs yet"}
          />
          <Stat label="Runway" value={burn.runwayMonths === null ? "Not shown" : `${burn.runwayMonths} months`} hint={burn.note} />
        </dl>
        <label className="mt-3 block max-w-xs text-xs text-muted">
          Cash on hand today (you type it)
          <input
            className={FIELD}
            inputMode="decimal"
            placeholder="Optional"
            value={cash}
            onChange={(event) => onCash(event.target.value)}
          />
        </label>
        <p className="mt-1 text-xs text-muted">
          Net burn is spending minus money collected: {money(burn.spend)} − {money(burn.collected)} = {money(burn.netBurn)} a month. No bank
          is connected, so your cash is what you type.
        </p>
      </section>

      <section aria-label="Margin by month">
        <h2 className="mb-2 text-sm font-medium">Revenue and costs by month</h2>
        <ol className="grid grid-cols-6 gap-2">
          {margins.map((month) => (
            <li key={month.month} className="flex flex-col items-center">
              <span className="text-[11px] tabular-nums text-muted">{month.margin === null ? "–" : `${month.margin}%`}</span>
              <span
                className="flex h-24 w-full items-end gap-0.5"
                title={`${month.label}: ${usd(month.revenue)} invoiced, ${usd(month.direct + month.other)} costs`}
              >
                <span
                  className={`w-1/2 rounded-t-md ${month.partial ? "border border-dashed border-ink" : "bg-ink"}`}
                  style={{ height: `${Math.max(2, (month.revenue / top) * 100)}%` }}
                />
                <span
                  className="w-1/2 rounded-t-md border border-ink"
                  style={{
                    height: `${Math.max(2, ((month.direct + month.other) / top) * 100)}%`,
                    backgroundImage: "repeating-linear-gradient(45deg, currentColor 0 2px, transparent 2px 5px)",
                  }}
                />
              </span>
              <span className="text-[11px] text-muted">{month.label.slice(0, 3)}</span>
            </li>
          ))}
        </ol>
        <p className="mt-1 text-xs text-muted">
          Solid: invoiced. Hatched: all costs. The percentage is gross margin. The dashed bar is this month so far.
        </p>
        <details className="mt-1 text-xs text-muted">
          <summary className="min-h-8 cursor-pointer py-1">Records behind each month</summary>
          {margins.map((month) => (
            <div key={month.month} className="mb-2">
              <p className="font-medium text-ink">
                {month.label} · {money(month.revenue)} in, {money(month.direct + month.other)} costs
              </p>
              <RefList refs={month.revenueRefs} onOpen={onOpen} />
              <CostRefs refs={month.costRefs} onExpense={onExpense} onBill={onBill} />
            </div>
          ))}
        </details>
      </section>

      <ProfitList title="Profit by customer" rows={profit.customers} onOpen={onOpen} onExpense={onExpense} onBill={onBill} />
      <ProfitList
        title="Profit by job"
        rows={profit.jobs}
        onOpen={onOpen}
        onExpense={onExpense}
        onBill={onBill}
        empty="No expense is tied to a job yet. Tie one when you add it."
      />
      <p className="text-xs text-muted">
        {money(profit.untied)} of costs are not tied to a customer or job (supplier bills and general expenses), so profit by customer and
        job is higher than your real profit.
      </p>
    </div>
  );
}

function RefList({ refs, onOpen }: { refs: Ref[]; onOpen: Open }) {
  return (
    <ul className="space-y-0.5">
      {refs.slice(0, 8).map((ref) => (
        <li key={ref.id}>
          <button type="button" className="min-h-8 text-left underline-offset-2 hover:underline" onClick={() => onOpen(ref.kind, ref.id)}>
            Invoice · {ref.label} · {money(ref.amount)}
          </button>
        </li>
      ))}
    </ul>
  );
}

function ProfitList({
  title,
  rows,
  empty,
  onOpen,
  onExpense,
  onBill,
}: { title: string; rows: Profit[]; empty?: string; onOpen: Open; onExpense: (id: string) => void; onBill: (id: string) => void }) {
  return (
    <section aria-label={title}>
      <h2 className="mb-2 text-sm font-medium">{title}</h2>
      {rows.length === 0 ? (
        <p className="rounded-2xl border border-line px-4 py-3 text-sm text-muted">{empty ?? "Nothing yet."}</p>
      ) : (
        <ul className="divide-y divide-line rounded-2xl border border-line">
          {rows.map((row) => (
            <li key={row.key} className="px-4 py-3">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <span className="text-sm font-medium">
                  {row.name} <span className="text-xs font-normal text-muted">{row.sub}</span>
                </span>
                <span className="text-sm font-semibold tabular-nums">
                  {money(row.profit)}
                  {row.margin === null ? "" : ` · ${row.margin}%`}
                </span>
              </div>
              <p className="text-xs text-muted">
                {money(row.revenue)} invoiced − {money(row.cost)} tied costs
              </p>
              <details className="mt-1 text-xs text-muted">
                <summary className="min-h-8 cursor-pointer py-1">Records behind this</summary>
                <RefList refs={row.revenueRefs} onOpen={onOpen} />
                <CostRefs refs={row.costRefs} onExpense={onExpense} onBill={onBill} />
              </details>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Stat({ label, value, hint, dashed }: { label: string; value: string; hint: string; dashed?: boolean }) {
  return (
    <div className={`rounded-2xl border p-3 ${dashed ? "border-dashed border-line" : "border-line"}`}>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-0.5 text-lg font-semibold tabular-nums">{value}</dd>
      <p className="text-xs text-muted">{hint}</p>
    </div>
  );
}
