"use client";

import { useMemo, useState } from "react";
import { type Scenario, applyScenario, money } from "../finance";
import { FIELD, shortDate } from "../format";
import type { Forecast } from "../insights";

type Toggle = { on: boolean };

export function ScenarioPanel({
  forecast,
  opening,
  averageRevenue,
}: { forecast: Forecast; opening: number | null; averageRevenue: number }) {
  const [hire, setHire] = useState({ on: false, monthlyCost: "4500", startWeek: "2" });
  const [price, setPrice] = useState({ on: false, pct: "5", startWeek: "0" });
  const [loan, setLoan] = useState({ on: false, amount: "20000", rate: "8", months: "12", startWeek: "0" });
  const scenario: Scenario = {
    ...(hire.on ? { hire: { monthlyCost: Number(hire.monthlyCost) || 0, startWeek: Math.max(0, Number(hire.startWeek) || 0) } } : {}),
    ...(price.on ? { price: { pct: Number(price.pct) || 0, startWeek: Math.max(0, Number(price.startWeek) || 0) } } : {}),
    ...(loan.on
      ? {
          loan: {
            amount: Number(loan.amount) || 0,
            annualRatePct: Number(loan.rate) || 0,
            months: Math.round(Number(loan.months)) || 0,
            startWeek: Math.max(0, Number(loan.startWeek) || 0),
          },
        }
      : {}),
  };
  const result = useMemo(
    () => applyScenario(forecast, scenario, averageRevenue, opening),
    [forecast, averageRevenue, opening, hire, price, loan],
  ); // eslint-disable-line react-hooks/exhaustive-deps
  const any = hire.on || price.on || loan.on;
  const baseLowest = forecast.lowest;
  const last = result.weeks[result.weeks.length - 1];

  return (
    <section aria-label="What if" className="space-y-3">
      <div>
        <h2 className="text-sm font-medium">What if you hire, change prices or borrow?</h2>
        <p className="text-xs text-muted">
          Switch on one or more. Each is added on top of the forecast above, and the assumptions are listed so you can judge them.
        </p>
      </div>
      <div className="grid gap-3 lg:grid-cols-3">
        <Card title="Hire someone" check={hire.on} onCheck={(on) => setHire({ ...hire, on })}>
          <Num
            label="Cost a month (pay and extras)"
            value={hire.monthlyCost}
            onChange={(monthlyCost) => setHire({ ...hire, monthlyCost })}
            step="100"
          />
          <Num
            label="Starts in week"
            value={String(Number(hire.startWeek) + 1)}
            onChange={(value) => setHire({ ...hire, startWeek: String(Math.max(0, Number(value) - 1)) })}
            step="1"
          />
        </Card>
        <Card title="Change your prices" check={price.on} onCheck={(on) => setPrice({ ...price, on })}>
          <Num label="Change in percent (use a minus to cut)" value={price.pct} onChange={(pct) => setPrice({ ...price, pct })} step="1" />
          <Num
            label="Starts in week"
            value={String(Number(price.startWeek) + 1)}
            onChange={(value) => setPrice({ ...price, startWeek: String(Math.max(0, Number(value) - 1)) })}
            step="1"
          />
        </Card>
        <Card title="Take a loan" check={loan.on} onCheck={(on) => setLoan({ ...loan, on })}>
          <Num label="Amount" value={loan.amount} onChange={(amount) => setLoan({ ...loan, amount })} step="1000" />
          <div className="grid grid-cols-2 gap-2">
            <Num label="Rate a year, %" value={loan.rate} onChange={(rate) => setLoan({ ...loan, rate })} step="0.5" />
            <Num label="Months to repay" value={loan.months} onChange={(months) => setLoan({ ...loan, months })} step="1" />
          </div>
          <Num
            label="Received in week"
            value={String(Number(loan.startWeek) + 1)}
            onChange={(value) => setLoan({ ...loan, startWeek: String(Math.max(0, Number(value) - 1)) })}
            step="1"
          />
        </Card>
      </div>

      {any ? (
        <>
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Stat label="Net over 13 weeks" value={money(result.net)} hint={`${delta(result.net - forecast.net)} vs without it`} />
            <Stat
              label="Cash at week 13"
              value={last.running === null ? "Type cash on hand" : money(last.running)}
              hint={
                last.running === null ? "Needed to show a balance" : `${delta(last.running - (opening ?? 0) - forecast.net)} vs without it`
              }
            />
            <Stat
              label="Lowest cash"
              value={result.lowest ? money(result.lowest.amount) : "Type cash on hand"}
              hint={
                result.lowest
                  ? `Week ${result.lowest.week + 1}${baseLowest ? ` · ${delta(result.lowest.amount - baseLowest.amount)} vs without it` : ""}`
                  : "Needed to show a balance"
              }
              warn={!!result.lowest && result.lowest.amount < 0}
            />
            <Stat label="Added in and out" value={`${result.lines.length} lines`} hint="Listed below" />
          </dl>
          <div className="overflow-x-auto rounded-2xl border border-line">
            <table className="w-full min-w-[30rem] text-left text-sm">
              <thead className="text-xs text-muted">
                <tr>
                  <th className="px-3 py-2 font-normal">Week</th>
                  <th className="px-2 py-2 text-right font-normal">Without</th>
                  <th className="px-2 py-2 text-right font-normal">With it</th>
                  <th className="px-3 py-2 text-right font-normal">Cash with it</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {result.weeks.map((week, index) => (
                  <tr key={week.index}>
                    <td className="px-3 py-1.5">{shortDate(forecast.weeks[index].start)}</td>
                    <td className="px-2 py-1.5 text-right tabular-nums text-muted">{money(forecast.weeks[index].net)}</td>
                    <td className="px-2 py-1.5 text-right tabular-nums">{money(week.net)}</td>
                    <td
                      className={`px-3 py-1.5 text-right tabular-nums ${week.running !== null && week.running < 0 ? "font-semibold" : ""}`}
                    >
                      {week.running === null ? "–" : money(week.running)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <details className="rounded-2xl border border-line px-4 py-2 text-sm">
            <summary className="min-h-9 cursor-pointer py-1">Lines this adds ({result.lines.length})</summary>
            <ul className="divide-y divide-line">
              {result.lines.map((line, index) => (
                <li key={`${line.week}-${line.label}-${index}`} className="flex justify-between gap-2 py-1.5 text-xs">
                  <span>
                    Week {line.week + 1} · {line.label}
                  </span>
                  <span className="tabular-nums">
                    {line.direction === "in" ? "+" : "−"}
                    {money(line.amount)}
                  </span>
                </li>
              ))}
            </ul>
          </details>
          <ul className="list-disc space-y-1 pl-4 text-xs text-muted">
            {result.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
          <p className="text-xs text-muted">This is a what-if, not advice. Nothing here changes a record.</p>
        </>
      ) : null}
    </section>
  );
}

const delta = (value: number) => (Math.abs(value) < 0.005 ? "no change" : `${value > 0 ? "+" : "−"}${money(Math.abs(value))}`);

function Card({
  title,
  check,
  onCheck,
  children,
}: { title: string; check: boolean; onCheck: (on: boolean) => void; children: React.ReactNode }) {
  return (
    <div className={`space-y-2 rounded-2xl border p-3 ${check ? "border-ink" : "border-line"}`}>
      <label className="flex min-h-9 items-center gap-2 text-sm font-medium">
        <input type="checkbox" checked={check} onChange={(event) => onCheck(event.target.checked)} />
        {title}
      </label>
      {check ? children : <p className="text-xs text-muted">Off</p>}
    </div>
  );
}

function Num({ label, value, onChange, step }: { label: string; value: string; onChange: (value: string) => void; step: string }) {
  return (
    <label className="block text-xs text-muted">
      {label}
      <input className={FIELD} type="number" step={step} value={value} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

function Stat({ label, value, hint, warn }: { label: string; value: string; hint: string; warn?: boolean }) {
  return (
    <div className={`rounded-2xl border p-3 ${warn ? "border-ink" : "border-dashed border-line"}`}>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-0.5 text-lg font-semibold tabular-nums">{value}</dd>
      <p className="text-xs text-muted">{hint}</p>
    </div>
  );
}
