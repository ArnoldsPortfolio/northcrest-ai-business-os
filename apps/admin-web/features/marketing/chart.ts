export type DayPoint = { day: string; spend: string; impressions: number; clicks: number; leads: number };
export type Metric = "spend" | "impressions" | "clicks" | "leads";

export const METRICS: { key: Metric; label: string; kind: "bars" | "line" }[] = [
  { key: "spend", label: "Spend", kind: "bars" },
  { key: "clicks", label: "Clicks", kind: "line" },
  { key: "impressions", label: "Impressions", kind: "line" },
  { key: "leads", label: "Leads (Meta)", kind: "bars" },
];

export const WIDTH = 320;
export const HEIGHT = 120;
const PAD = { left: 4, right: 4, top: 8, bottom: 6 };

export function measureOf(point: DayPoint, metric: Metric): number {
  return metric === "spend" ? Number(point.spend) : point[metric];
}

export type Plot = { x: number; y: number; value: number; day: string };

/** Turns a daily series into x/y positions inside the chart box. The top of the box is the largest day, so a flat zero series sits on the floor. */
export function plot(points: DayPoint[], metric: Metric): { plots: Plot[]; max: number; step: number } {
  const values = points.map((point) => measureOf(point, metric));
  const max = Math.max(0, ...values);
  const inner = { w: WIDTH - PAD.left - PAD.right, h: HEIGHT - PAD.top - PAD.bottom };
  const step = points.length > 1 ? inner.w / (points.length - 1) : inner.w;
  const plots = points.map((point, index) => ({
    x: round(PAD.left + (points.length > 1 ? index * step : inner.w / 2)),
    y: round(PAD.top + inner.h - (max > 0 ? (measureOf(point, metric) / max) * inner.h : 0)),
    value: measureOf(point, metric),
    day: point.day,
  }));
  return { plots, max, step };
}

export function linePath(plots: Plot[]): string {
  return plots.map((item, index) => `${index === 0 ? "M" : "L"}${item.x} ${item.y}`).join(" ");
}

/** The line closed down to the floor, for a soft fill under it. */
export function areaPath(plots: Plot[]): string {
  if (plots.length === 0) return "";
  const floor = HEIGHT - PAD.bottom;
  return `${linePath(plots)} L${plots[plots.length - 1].x} ${floor} L${plots[0].x} ${floor} Z`;
}

export function barWidth(count: number): number {
  const slot = (WIDTH - PAD.left - PAD.right) / Math.max(count, 1);
  return Math.max(1, Math.min(18, round(slot * 0.7)));
}

export const FLOOR = HEIGHT - PAD.bottom;

export function total(points: DayPoint[], metric: Metric): number {
  return points.reduce((sum, point) => sum + measureOf(point, metric), 0);
}

export function shortDay(day: string): string {
  const [, month, date] = day.split("-");
  return `${Number(month)}/${Number(date)}`;
}

export function hasData(points: DayPoint[]): boolean {
  return points.some((point) => METRICS.some(({ key }) => measureOf(point, key) > 0));
}

function round(value: number): number {
  return Math.round(value * 100) / 100;
}
