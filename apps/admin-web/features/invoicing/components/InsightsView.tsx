"use client";

import { Button } from "@/components/ui/button";
import type { DiscountOffer } from "../finance";
import { usd } from "../format";
import {
  type Aging,
  type Anomaly,
  BUCKETS,
  type Go,
  type Kpi,
  type Ref,
  type SlowPayer,
  type SummaryLine,
  type TrendMonth,
} from "../insights";
import { DiscountPanel } from "./DiscountPanel";

type Open = (kind: "customer" | "supplier", id: string) => void;

export type InsightsData = {
  summary: { title: string; lines: SummaryLine[] };
  kpis: Kpi[];
  trend: TrendMonth[];
  receivableAging: Aging;
  payableAging: Aging;
  slow: SlowPayer[];
  anomalies: Anomaly[];
  discounts: { offers: DiscountOffer[]; missed: number; potential: number };
};

export function InsightsView({
  data,
  onOpen,
  onGo,
  onOpenBill,
}: { data: InsightsData; onOpen: Open; onGo: (go: Go) => void; onOpenBill: (id: string) => void }) {
  return (
    <div className="space-y-8">
      <section aria-label="Summary">
        <h2 className="mb-2 text-sm font-medium">{data.summary.title}</h2>
        <ul className="divide-y divide-line rounded-2xl border border-line">
          {data.summary.lines.map((line) => (
            <li key={line.text} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
              <p className="min-w-0 flex-1 text-sm">{line.text}</p>
              <Button type="button" size="sm" variant="ghost" onClick={() => onGo(line.go)}>
                See {line.source}
              </Button>
            </li>
          ))}
        </ul>
        <p className="mt-1 text-xs text-muted">
          Written from your invoices by fixed rules, not guessed. Each line opens the records it is based on.
        </p>
      </section>

      <section aria-label="Key numbers">
        <h2 className="mb-2 text-sm font-medium">Key numbers</h2>
        <ul className="grid gap-3 sm:grid-cols-2">
          {data.kpis.map((kpi) => (
            <li key={kpi.key} className="raised flex flex-col rounded-2xl p-4">
              <span className="text-xs text-muted">{kpi.label}</span>
              <span className="mt-1 text-2xl font-semibold tabular-nums">
                {kpi.value === null ? "Not enough data" : kpi.unit === "days" ? `${kpi.value} days` : usd(kpi.value)}
              </span>
              <details className="mt-2 text-xs text-muted">
                <summary className="cursor-pointer min-h-8 py-1">How this is worked out</summary>
                <p className="mb-2">{kpi.how}</p>
                <Refs refs={kpi.refs} onOpen={onOpen} />
              </details>
            </li>
          ))}
        </ul>
        <p className="mt-1 text-xs text-muted">
          Gross margin, burn and runway are on the Profit tab. They use your approved costs, and runway needs the cash you type.
        </p>
      </section>

      <DiscountPanel
        offers={data.discounts.offers}
        missed={data.discounts.missed}
        potential={data.discounts.potential}
        onOpen={onOpenBill}
      />

      <Trend months={data.trend} onOpen={onOpen} />

      <AgingTable title="Who owes you" aging={data.receivableAging} onOpen={onOpen} />
      <AgingTable title="Who you owe" aging={data.payableAging} onOpen={onOpen} />

      <section aria-label="Slow payers">
        <h2 className="mb-2 text-sm font-medium">Customers who pay late</h2>
        {data.slow.length === 0 ? (
          <p className="rounded-2xl border border-line px-4 py-3 text-sm text-muted">
            No customer is paying a week or more late on average.
          </p>
        ) : (
          <ul className="divide-y divide-line rounded-2xl border border-line">
            {data.slow.map((payer) => (
              <li key={payer.customer} className="px-4 py-3">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <span className="text-sm font-medium">{payer.customer}</span>
                  <span className="text-xs text-muted">Owes {usd(payer.openBalance)} now</span>
                </div>
                <p className="text-xs text-muted">{payer.reason}</p>
                <details className="mt-1 text-xs text-muted">
                  <summary className="min-h-8 cursor-pointer py-1">Invoices behind this</summary>
                  <Refs refs={payer.refs} onOpen={onOpen} />
                </details>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-label="Unusual items">
        <h2 className="mb-2 text-sm font-medium">Unusual items to look at</h2>
        {data.anomalies.length === 0 ? (
          <p className="rounded-2xl border border-line px-4 py-3 text-sm text-muted">Nothing looks out of the ordinary.</p>
        ) : (
          <ul className="divide-y divide-line rounded-2xl border border-line">
            {data.anomalies.map((item) => (
              <li key={`${item.kind}-${item.id}`} className="flex flex-wrap items-start justify-between gap-3 px-4 py-3">
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium">
                    {item.who}{" "}
                    <span className="text-xs font-normal text-muted">
                      {item.number || "No number"} · {usd(item.amount)}
                    </span>
                    <span
                      className={`ml-2 rounded-full border px-2 py-0.5 text-[10px] ${item.severity === "high" ? "border-ink" : "border-dashed border-line text-muted"}`}
                    >
                      {item.severity === "high" ? "Look first" : "Look"}
                    </span>
                  </p>
                  <ul className="mt-1 list-disc space-y-0.5 pl-4 text-xs text-muted">
                    {item.reasons.map((reason) => (
                      <li key={reason}>{reason}</li>
                    ))}
                  </ul>
                </div>
                <Button type="button" size="sm" variant="outline" onClick={() => onOpen(item.kind, item.id)}>
                  Open
                </Button>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-1 text-xs text-muted">These are flags for a person to judge. Nothing is blocked or changed because of them.</p>
      </section>
    </div>
  );
}

function Refs({ refs, onOpen }: { refs: Ref[]; onOpen: Open }) {
  if (refs.length === 0) return <p>No invoices.</p>;
  return (
    <ul className="space-y-0.5">
      {refs.slice(0, 12).map((ref) => (
        <li key={`${ref.kind}-${ref.id}`}>
          <button type="button" className="min-h-8 text-left underline-offset-2 hover:underline" onClick={() => onOpen(ref.kind, ref.id)}>
            {ref.label} · {usd(ref.amount)}
          </button>
        </li>
      ))}
      {refs.length > 12 ? <li>and {refs.length - 12} more</li> : null}
    </ul>
  );
}

function Trend({ months, onOpen }: { months: TrendMonth[]; onOpen: Open }) {
  const top = Math.max(1, ...months.map((item) => item.amount));
  return (
    <section aria-label="Invoiced by month">
      <h2 className="mb-2 text-sm font-medium">Invoiced by month</h2>
      <ol className="grid grid-cols-6 gap-2">
        {months.map((item, index) => (
          <li key={item.month} className="flex flex-col items-center">
            <span className="text-[11px] tabular-nums text-muted">{usd(item.amount)}</span>
            <span className="flex h-20 w-full items-end">
              <span
                className={`w-full rounded-t-md ${index === months.length - 1 ? "border border-dashed border-ink" : "bg-ink"}`}
                style={{ height: `${Math.max(2, (item.amount / top) * 100)}%` }}
              />
            </span>
            <span className="text-[11px] text-muted">{item.label.slice(0, 3)}</span>
          </li>
        ))}
      </ol>
      <p className="mt-1 text-xs text-muted">
        The dashed bar is this month so far. Revenue here means invoices you issued, whether or not they are paid.
      </p>
      <details className="mt-1 text-xs text-muted">
        <summary className="min-h-8 cursor-pointer py-1">Invoices behind each month</summary>
        {months.map((item) => (
          <div key={item.month} className="mb-2">
            <p className="font-medium text-ink">{item.label}</p>
            <Refs refs={item.refs} onOpen={onOpen} />
          </div>
        ))}
      </details>
    </section>
  );
}

function AgingTable({ title, aging, onOpen }: { title: string; aging: Aging; onOpen: Open }) {
  return (
    <section aria-label={title}>
      <h2 className="mb-2 text-sm font-medium">
        {title} <span className="font-normal text-muted">· {usd(aging.total)} in total</span>
      </h2>
      {aging.rows.length === 0 ? (
        <p className="rounded-2xl border border-line px-4 py-3 text-sm text-muted">Nothing open.</p>
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-line">
          <table className="w-full min-w-[34rem] text-left text-sm">
            <thead className="text-xs text-muted">
              <tr>
                <th className="px-4 py-2 font-normal">Name</th>
                {BUCKETS.map((label) => (
                  <th key={label} className="px-2 py-2 text-right font-normal">
                    {label}
                  </th>
                ))}
                <th className="px-4 py-2 text-right font-normal">Total</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {aging.rows.map((row) => (
                <tr key={row.name} className="align-top">
                  <td className="px-4 py-2">
                    <details>
                      <summary className="min-h-8 cursor-pointer py-1">{row.name}</summary>
                      <div className="pb-2 text-xs text-muted">
                        <Refs refs={row.refs} onOpen={onOpen} />
                      </div>
                    </details>
                  </td>
                  {row.amounts.map((amount, index) => (
                    <td
                      key={BUCKETS[index]}
                      className={`px-2 py-2 text-right tabular-nums ${amount === 0 ? "text-muted" : index > 1 ? "font-semibold" : ""}`}
                    >
                      {amount === 0 ? "–" : usd(amount)}
                    </td>
                  ))}
                  <td className="px-4 py-2 text-right tabular-nums">{usd(row.total)}</td>
                </tr>
              ))}
              <tr className="text-xs text-muted">
                <td className="px-4 py-2">All</td>
                {aging.totals.map((amount, index) => (
                  <td key={BUCKETS[index]} className="px-2 py-2 text-right tabular-nums">
                    {amount === 0 ? "–" : usd(amount)}
                  </td>
                ))}
                <td className="px-4 py-2 text-right tabular-nums">{usd(aging.total)}</td>
              </tr>
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
