"use client";

import { useState } from "react";
import {
  type DayPoint,
  FLOOR,
  HEIGHT,
  METRICS,
  type Metric,
  WIDTH,
  areaPath,
  barWidth,
  hasData,
  linePath,
  measureOf,
  plot,
  shortDay,
  total,
} from "./chart";
import { adCount, adMoney } from "./metaAds";

/** Four small charts, one per measure, over the chosen dates. Each has the same days along the bottom. */
export function MetaCharts({ daily, currency }: { daily: DayPoint[]; currency: string }) {
  if (!hasData(daily)) return <p className="text-sm text-muted">No daily results to chart yet.</p>;
  return (
    <section aria-label="Meta ads charts" className="grid gap-3 sm:grid-cols-2">
      {METRICS.map(({ key, label, kind }) => (
        <MetricChart key={key} metric={key} label={label} kind={kind} daily={daily} currency={currency} />
      ))}
    </section>
  );
}

function format(metric: Metric, value: number, currency: string): string {
  return metric === "spend" ? adMoney(value.toFixed(2), currency) : adCount(value);
}

function MetricChart({
  metric,
  label,
  kind,
  daily,
  currency,
}: { metric: Metric; label: string; kind: "bars" | "line"; daily: DayPoint[]; currency: string }) {
  const [hover, setHover] = useState<number | null>(null);
  const { plots, max } = plot(daily, metric);
  const shown = hover === null ? null : plots[hover];
  const width = barWidth(daily.length);
  return (
    <figure className="glass-tile m-0 rounded-2xl p-3">
      <figcaption className="flex items-baseline justify-between gap-2 text-sm text-ink">
        <span className="font-bold">{label}</span>
        <span className="text-xs text-muted">
          {shown
            ? `${shortDay(shown.day)}: ${format(metric, shown.value, currency)}`
            : `Total ${format(metric, total(daily, metric), currency)}`}
        </span>
      </figcaption>
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label={`${label} per day, from ${shortDay(daily[0].day)} to ${shortDay(daily[daily.length - 1].day)}. Highest day ${format(metric, max, currency)}.`}
        className="mt-1 h-28 w-full"
        onMouseLeave={() => setHover(null)}
      >
        <line x1="0" x2={WIDTH} y1={FLOOR} y2={FLOOR} className="stroke-ink/20" strokeWidth="1" />
        {kind === "line" ? (
          <>
            <path d={areaPath(plots)} className="fill-accent/15" />
            <path d={linePath(plots)} className="fill-none stroke-accent" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
          </>
        ) : (
          plots.map((item) => (
            <rect
              key={item.day}
              x={item.x - width / 2}
              y={item.y}
              width={width}
              height={Math.max(FLOOR - item.y, item.value > 0 ? 1 : 0)}
              rx="2"
              className="fill-accent"
            />
          ))
        )}
        {plots.map((item, index) => (
          <rect
            key={`hit-${item.day}`}
            x={item.x - WIDTH / plots.length / 2}
            y="0"
            width={WIDTH / plots.length}
            height={HEIGHT}
            fill="transparent"
            onMouseEnter={() => setHover(index)}
          >
            <title>{`${shortDay(item.day)}: ${format(metric, measureOf(daily[index], metric), currency)}`}</title>
          </rect>
        ))}
        {shown ? <circle cx={shown.x} cy={shown.y} r="3.5" className="fill-accent stroke-white" strokeWidth="1.5" /> : null}
      </svg>
      <div className="flex justify-between text-[11px] text-muted">
        <span>{shortDay(daily[0].day)}</span>
        <span>Top {format(metric, max, currency)}</span>
        <span>{shortDay(daily[daily.length - 1].day)}</span>
      </div>
    </figure>
  );
}
