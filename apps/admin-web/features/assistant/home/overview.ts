/** The Home cards: revenue against the monthly goal, what is coming up, and where new leads came from. */

export type MonthFigures = {
  revenue: string | null;
  sales: number | null;
  new_leads: number | null;
  goal: string | null;
  percent_of_goal: number | null;
};
export type UpcomingItem = { kind: string; title: string; starts_at: string; ends_at?: string; location?: string };
export type FeedItem = { id: string; source: string; created_at: string; name: string };
export type HomeOverview = { month: MonthFigures; upcoming: UpcomingItem[]; lead_feed: FeedItem[] };

export function moneyText(value: string | number | null): string {
  if (value === null || value === "") return "not recorded";
  const parsed = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(parsed)) return "not recorded";
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(parsed);
}

/** Bar width in percent. It never leaves 0 to 100, so a big month does not break the card. */
export function barWidth(percent: number | null): number {
  if (percent === null || !Number.isFinite(percent)) return 0;
  return Math.max(0, Math.min(100, percent));
}

export function goalLine(month: MonthFigures): string {
  if (month.goal === null || month.percent_of_goal === null) return "No monthly goal yet";
  return `${month.percent_of_goal}% of the ${moneyText(month.goal)} goal`;
}

export function whenLabel(iso: string, now: Date): string {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return "";
  const day = (date: Date) => `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`;
  const time = at.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
  const tomorrow = new Date(now);
  tomorrow.setDate(now.getDate() + 1);
  if (day(at) === day(now)) return `Today ${time}`;
  if (day(at) === day(tomorrow)) return `Tomorrow ${time}`;
  return `${at.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" })} ${time}`;
}

export function agoLabel(iso: string, now: Date): string {
  const minutes = Math.round((now.getTime() - new Date(iso).getTime()) / 60_000);
  if (!Number.isFinite(minutes) || minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return `${Math.round(hours / 24)} d ago`;
}

export function sourceLabel(source: string): string {
  const cleaned = source.replace(/[_-]+/g, " ").trim();
  return cleaned ? cleaned.charAt(0).toUpperCase() + cleaned.slice(1) : "Direct";
}

/** The goal the owner typed, as a number the server accepts. Null means it is not a usable amount. */
export function parseGoal(text: string): number | null {
  const value = Number(text.replace(/[$,\s]/g, ""));
  return Number.isFinite(value) && value > 0 && value <= 1_000_000_000 ? value : null;
}
