"use client";

import { useMemo, useState } from "react";
import { FIELD, shortDate, usd } from "../format";
import { DEFAULT_FORECAST, type ForecastOptions, buildForecast } from "../insights";
import type { Payable, Receivable } from "../types";
import { ScenarioPanel } from "./ScenarioPanel";
import { Hatch } from "./bits";

type Open = (kind: "customer" | "supplier", id: string) => void;
const PRESETS: { label: string; apply: Partial<ForecastOptions> }[] = [
  { label: "As things stand", apply: { lateDays: 0, delayBillDays: 0 } },
  { label: "Customers pay 30 days late", apply: { lateDays: 30, delayBillDays: 0 } },
  { label: "I pay bills 15 days later", apply: { lateDays: 0, delayBillDays: 15 } },
];

export function ForecastView({
  receivables,
  payables,
  today,
  cash,
  onCash,
  averageRevenue,
  onOpen,
}: {
  receivables: Receivable[];
  payables: Payable[];
  today: string;
  cash: string;
  onCash: (value: string) => void;
  averageRevenue: number;
  onOpen: Open;
}) {
  const [options, setOptions] = useState<ForecastOptions>(DEFAULT_FORECAST);
  const [picked, setPicked] = useState<number | null>(null);
  const opening = cash.trim() === "" || Number.isNaN(Number(cash)) ? null : Number(cash);
  const live = { ...options, opening };
  const forecast = useMemo(
    () => buildForecast(receivables, payables, today, live),
    [receivables, payables, today, live.lateDays, live.delayBillDays, live.includeDisputed, live.opening],
  ); // eslint-disable-line react-hooks/exhaustive-deps
  const base = useMemo(
    () => buildForecast(receivables, payables, today, { ...DEFAULT_FORECAST, opening }),
    [receivables, payables, today, opening],
  );
  const scale = Math.max(1, ...forecast.weeks.flatMap((week) => [week.inflow, week.outflow]));
  const week = picked === null ? null : forecast.weeks[picked];
  const changed = options.lateDays !== 0 || options.delayBillDays !== 0 || options.includeDisputed;

  return (
    <section aria-label="Cash forecast" className="space-y-4">
      <div>
        <h2 className="text-sm font-medium">Next 13 weeks</h2>
        <p className="text-xs text-muted">
          Built from the invoices and bills you have today. Open any week to see exactly which ones are in it, and why.
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <label className="text-xs text-muted">
          Cash on hand today (you type it)
          <input
            className={FIELD}
            inputMode="decimal"
            placeholder="Optional"
            value={cash}
            onChange={(event) => onCash(event.target.value)}
          />
        </label>
        <label className="text-xs text-muted">
          What if customers pay later?
          <select
            className={FIELD}
            value={options.lateDays}
            onChange={(event) => setOptions({ ...options, lateDays: Number(event.target.value) })}
          >
            <option value={0}>As they usually do</option>
            <option value={15}>15 days later still</option>
            <option value={30}>30 days later still</option>
          </select>
        </label>
        <label className="text-xs text-muted">
          What if you pay bills later?
          <select
            className={FIELD}
            value={options.delayBillDays}
            onChange={(event) => setOptions({ ...options, delayBillDays: Number(event.target.value) })}
          >
            <option value={0}>On the due date</option>
            <option value={15}>15 days later</option>
            <option value={30}>30 days later</option>
          </select>
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {PRESETS.map((preset) => (
          <button
            key={preset.label}
            type="button"
            className="min-h-9 rounded-full border border-line px-3 text-xs text-muted hover:text-ink"
            onClick={() => setOptions({ ...options, ...preset.apply })}
          >
            {preset.label}
          </button>
        ))}
        <label className="flex min-h-9 items-center gap-2 text-xs text-muted">
          <input
            type="checkbox"
            checked={options.includeDisputed}
            onChange={(event) => setOptions({ ...options, includeDisputed: event.target.checked })}
          />
          Count disputed invoices
        </label>
      </div>

      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat
          label="Expected in"
          value={usd(forecast.inflow)}
          hint={changed ? `${diff(forecast.inflow - base.inflow)} vs as things stand` : "13 weeks"}
        />
        <Stat
          label="Expected out"
          value={usd(forecast.outflow)}
          hint={changed ? `${diff(forecast.outflow - base.outflow)} vs as things stand` : "13 weeks"}
        />
        <Stat
          label="Net"
          value={usd(forecast.net)}
          hint={changed ? `${diff(forecast.net - base.net)} vs as things stand` : "In minus out"}
        />
        <Stat
          label="Lowest cash"
          value={forecast.lowest ? usd(forecast.lowest.amount) : "Type cash on hand"}
          hint={
            forecast.lowest
              ? `Week ${forecast.lowest.week + 1}${forecast.lowest.amount < 0 ? " · below zero" : ""}${changed && base.lowest ? ` · ${forecast.lowest.amount - base.lowest.amount === 0 ? "same as now" : `${usd(Math.abs(forecast.lowest.amount - base.lowest.amount))} ${forecast.lowest.amount < base.lowest.amount ? "lower" : "higher"} than as things stand`}` : ""}`
              : "Needed to show a balance"
          }
          warn={!!forecast.lowest && forecast.lowest.amount < 0}
        />
      </dl>

      <div className="overflow-x-auto pb-2">
        <ol className="flex min-w-max items-stretch gap-1" aria-label="Weeks">
          {forecast.weeks.map((item) => {
            const active = picked === item.index;
            const empty = item.items.length === 0;
            return (
              <li key={item.index}>
                <button
                  type="button"
                  disabled={empty}
                  aria-pressed={active}
                  aria-label={`Week ${item.index + 1}, from ${shortDate(item.start)}: ${usd(item.inflow)} in, ${usd(item.outflow)} out`}
                  onClick={() => setPicked(active ? null : item.index)}
                  className={`flex w-14 flex-col items-center rounded-lg px-1 py-1 ${active ? "bg-ink/10" : "hover:bg-ink/5"} ${empty ? "opacity-40" : ""}`}
                >
                  <span className="flex h-16 w-8 items-end">
                    <span
                      className="relative w-full overflow-hidden rounded-t-md border border-ink"
                      style={{ height: `${(item.inflow / scale) * 100}%` }}
                    >
                      <Hatch />
                    </span>
                  </span>
                  <span className="my-1 h-px w-full bg-line" />
                  <span className="flex h-16 w-8 items-start">
                    <span className="w-full rounded-b-md bg-ink" style={{ height: `${(item.outflow / scale) * 100}%` }} />
                  </span>
                  <span className="mt-1 text-[10px] text-muted">{shortDate(item.start)}</span>
                  {item.running !== null ? (
                    <span className={`text-[10px] tabular-nums ${item.running < 0 ? "font-semibold" : "text-muted"}`}>
                      {usd(Math.round(item.running))}
                    </span>
                  ) : null}
                </button>
              </li>
            );
          })}
        </ol>
      </div>
      <p className="text-xs text-muted">
        Hatched, above the line: money expected in. Solid, below: bills going out. Both are expectations, not money in the bank.
      </p>

      {week ? (
        <div className="rounded-2xl border border-line p-4" role="region" aria-label={`Week ${week.index + 1} detail`}>
          <h3 className="mb-2 text-sm font-medium">
            Week {week.index + 1} · {shortDate(week.start)} to {shortDate(week.end)} · net {usd(week.net)}
          </h3>
          <ul className="divide-y divide-line">
            {week.items.map((item) => (
              <li key={`${item.kind}-${item.id}`} className="flex flex-wrap items-start justify-between gap-2 py-2">
                <div className="min-w-0 flex-1">
                  <button
                    type="button"
                    className="min-h-8 text-left text-sm font-medium underline-offset-2 hover:underline"
                    onClick={() => onOpen(item.kind, item.id)}
                  >
                    {item.kind === "customer" ? "In" : "Out"} · {item.label}
                  </button>
                  <p className="text-xs text-muted">{item.why}</p>
                </div>
                <span className="text-sm tabular-nums">{usd(item.amount)}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {forecast.left.length ? (
        <details className="rounded-2xl border border-line px-4 py-2 text-sm">
          <summary className="min-h-9 cursor-pointer py-1">Left out of the forecast ({forecast.left.length})</summary>
          <ul className="divide-y divide-line">
            {forecast.left.map((item) => (
              <li key={`${item.kind}-${item.id}`} className="flex flex-wrap items-start justify-between gap-2 py-2">
                <div className="min-w-0 flex-1">
                  <button
                    type="button"
                    className="min-h-8 text-left text-sm underline-offset-2 hover:underline"
                    onClick={() => onOpen(item.kind, item.id)}
                  >
                    {item.label}
                  </button>
                  <p className="text-xs text-muted">{item.reason}</p>
                </div>
                <span className="text-sm tabular-nums">{usd(item.amount)}</span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}

      <ScenarioPanel forecast={forecast} opening={opening} averageRevenue={averageRevenue} />

      <details className="rounded-2xl border border-line px-4 py-2 text-sm">
        <summary className="min-h-9 cursor-pointer py-1">How this forecast is built</summary>
        <ul className="list-disc space-y-1 pb-2 pl-4 text-xs text-muted">
          {forecast.assumptions.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      </details>
    </section>
  );
}

const diff = (value: number) => (value === 0 ? "same total, timing may differ" : `${value > 0 ? "+" : "−"}${usd(Math.abs(value))}`);

function Stat({ label, value, hint, warn }: { label: string; value: string; hint: string; warn?: boolean }) {
  return (
    <div className={`rounded-2xl border p-3 ${warn ? "border-ink" : "border-dashed border-line"}`}>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-0.5 text-lg font-semibold tabular-nums">{value}</dd>
      <p className="text-xs text-muted">{hint}</p>
    </div>
  );
}
