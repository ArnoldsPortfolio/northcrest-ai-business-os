"use client";

import { useMemo, useState } from "react";
import { shortDate, usd } from "../format";
import type { Cash, CashItem, CashSide } from "../types";
import { Hatch } from "./bits";

const HEIGHT = 64;

export function CashTimeline({
  cash,
  compact,
  onOpen,
}: { cash: Cash; compact?: boolean; onOpen: (kind: "customer" | "supplier", id: string) => void }) {
  const [picked, setPicked] = useState<string | null>(null);
  const columns = useMemo(
    () => [
      { key: "overdue", label: "Overdue", date: "", incoming: cash.overdue.incoming, outgoing: cash.overdue.outgoing },
      ...cash.days.map((d) => ({ key: d.date, label: shortDate(d.date), date: d.date, incoming: d.incoming, outgoing: d.outgoing })),
    ],
    [cash],
  );
  const scale = Math.max(
    1,
    ...columns.flatMap((c) => [
      c.incoming.invoiced,
      c.incoming.paid + c.incoming.expected,
      c.outgoing.invoiced,
      c.outgoing.paid + c.outgoing.expected,
    ]),
  );
  const chosen = columns.find((c) => c.key === picked);
  const t = cash.totals;

  return (
    <section aria-label="Cash timeline">
      <dl className="mb-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat label="Expected in" value={usd(t.incomingExpected)} hint="Unpaid, by due date" />
        <Stat label="Expected out" value={usd(t.outgoingExpected)} hint="Unpaid bills" />
        <Stat label="Net expected" value={usd(t.netExpected)} hint="Not money in the bank" />
        <Stat label="Actually received" value={usd(t.incomingPaid)} hint={`${usd(t.outgoingPaid)} paid out · last 7 days`} solid />
      </dl>
      <Legend />
      <div className="overflow-x-auto pb-2">
        <ol className="flex min-w-max items-stretch gap-1" aria-label="Days">
          {columns.map((col) => {
            const active = picked === col.key;
            const empty = col.incoming.items.length + col.outgoing.items.length === 0 && col.incoming.paid + col.outgoing.paid === 0;
            const today = col.date === cash.today;
            return (
              <li key={col.key}>
                <button
                  type="button"
                  disabled={empty}
                  aria-pressed={active}
                  aria-label={`${col.label}: ${usd(col.incoming.expected)} expected in, ${usd(col.outgoing.expected)} expected out`}
                  onClick={() => setPicked(active ? null : col.key)}
                  className={`flex w-12 flex-col items-center rounded-lg px-1 py-1 ${active ? "bg-ink/10" : "hover:bg-ink/5"} ${empty ? "opacity-40" : ""}`}
                >
                  <Bar side={col.incoming} scale={scale} up />
                  <span className={`my-1 h-px w-full ${today ? "bg-ink" : "bg-line"}`} />
                  <Bar side={col.outgoing} scale={scale} />
                  <span className={`mt-1 text-[10px] ${today ? "font-semibold" : "text-muted"}`}>{col.label}</span>
                </button>
              </li>
            );
          })}
        </ol>
      </div>
      {!compact && chosen ? <Behind label={chosen.label} incoming={chosen.incoming} outgoing={chosen.outgoing} onOpen={onOpen} /> : null}
      {compact && chosen ? <Behind label={chosen.label} incoming={chosen.incoming} outgoing={chosen.outgoing} onOpen={onOpen} /> : null}
    </section>
  );
}

function Bar({ side, scale, up }: { side: CashSide; scale: number; up?: boolean }) {
  const px = (value: number) => Math.round((value / scale) * HEIGHT);
  return (
    <span className={`relative flex w-8 ${up ? "items-end" : "items-start"}`} style={{ height: HEIGHT }} aria-hidden>
      {side.invoiced > 0 ? (
        <span
          className="absolute inset-x-0 border border-dashed border-ink/50"
          style={{ height: px(side.invoiced), [up ? "bottom" : "top"]: 0 }}
        />
      ) : null}
      <span className={`absolute inset-x-1 flex ${up ? "flex-col-reverse" : "flex-col"}`} style={{ [up ? "bottom" : "top"]: 0 }}>
        {side.paid > 0 ? <span className="bg-ink" style={{ height: Math.max(2, px(side.paid)) }} /> : null}
        {side.expected > 0 ? (
          <span
            className="border border-ink/70"
            style={{
              height: Math.max(2, px(side.expected)),
              backgroundImage: "repeating-linear-gradient(45deg, currentColor 0 2px, transparent 2px 5px)",
            }}
          />
        ) : null}
      </span>
    </span>
  );
}

function Stat({ label, value, hint, solid }: { label: string; value: string; hint: string; solid?: boolean }) {
  return (
    <div className={`rounded-2xl border p-3 ${solid ? "border-ink/60" : "border-dashed border-ink/40"}`}>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="display text-lg leading-tight">{value}</dd>
      <p className="text-[11px] text-muted">{hint}</p>
    </div>
  );
}

function Legend() {
  return (
    <ul className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted" aria-label="Key">
      <li className="flex items-center gap-1.5">
        <span aria-hidden className="inline-block h-3 w-3 bg-ink" /> Paid: money already received or sent
      </li>
      <li className="flex items-center gap-1.5">
        <Hatch /> Expected: unpaid, due that day
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden className="inline-block h-3 w-3 border border-dashed border-ink/60" /> Invoiced: the full invoice amount
      </li>
      <li>Bars above the line are money in. Bars below are money out.</li>
    </ul>
  );
}

function Behind({
  label,
  incoming,
  outgoing,
  onOpen,
}: { label: string; incoming: CashSide; outgoing: CashSide; onOpen: (kind: "customer" | "supplier", id: string) => void }) {
  return (
    <div className="mt-2 rounded-2xl border border-line p-3" role="region" aria-label={`Invoices behind ${label}`}>
      <p className="mb-2 text-sm font-medium">{label}</p>
      <div className="grid gap-4 sm:grid-cols-2">
        <Group title="Money in" side={incoming} onOpen={onOpen} />
        <Group title="Money out" side={outgoing} onOpen={onOpen} />
      </div>
    </div>
  );
}

function Group({ title, side, onOpen }: { title: string; side: CashSide; onOpen: (kind: "customer" | "supplier", id: string) => void }) {
  return (
    <div>
      <p className="text-xs text-muted">
        {title}: {usd(side.expected)} expected{side.paid > 0 ? `, ${usd(side.paid)} paid` : ""}
      </p>
      {side.items.length === 0 ? <p className="text-xs text-muted">Nothing expected.</p> : null}
      <ul className="mt-1 space-y-1">
        {side.items.map((item: CashItem) => (
          <li key={`${item.kind}-${item.id}`}>
            <button
              type="button"
              onClick={() => onOpen(item.kind, item.id)}
              className="flex w-full items-center justify-between gap-2 rounded-lg px-2 py-1 text-left text-sm hover:bg-ink/5"
            >
              <span className="truncate">
                {item.label || "Unknown"} <span className="text-xs text-muted">{item.number}</span>
                {item.held ? <span className="ml-1 text-xs">(held for review)</span> : null}
              </span>
              <span className="tabular-nums">{usd(item.amount)}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
