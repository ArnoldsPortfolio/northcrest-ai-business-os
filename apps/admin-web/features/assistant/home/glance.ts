/** Glance figures from leads, quotes, and invoices. Null means the desk has no figure to show. */

export type LeadStamp = { created_at: string };
export type QuoteRow = { status: string; total_amount: string | number | null };
export type InvoiceRow = { status: string; balance_amount: string | number | null };

export type GlanceFigures = {
  leadsToday: number | null;
  quotesOut: number | null;
  owed: number | null;
};

const CLOSED_QUOTE = new Set(["accepted", "declined", "lost", "expired", "paid", "void"]);

export function leadsToday(leads: LeadStamp[] | null, now: Date): number | null {
  if (!leads) return null;
  const day = dayKey(now);
  return leads.filter((lead) => dayKey(new Date(lead.created_at)) === day).length;
}

export function quotesOutTotal(quotes: QuoteRow[] | null): number | null {
  if (!quotes) return null;
  const open = quotes.filter((row) => !CLOSED_QUOTE.has(row.status));
  return sumKnown(
    open.map((row) => asNumber(row.total_amount)),
    open.length === 0,
  );
}

export function owedTotal(invoices: InvoiceRow[] | null): number | null {
  if (!invoices) return null;
  const open = invoices.filter((row) => row.status !== "paid");
  return sumKnown(
    open.map((row) => asNumber(row.balance_amount)),
    open.length === 0,
  );
}

export function figureText(value: number | null, money: boolean): string {
  if (value === null || Number.isNaN(value)) return "not recorded";
  if (!money) return String(value);
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(value);
}

function sumKnown(amounts: Array<number | null>, empty: boolean): number | null {
  const known = amounts.filter((value): value is number => value !== null);
  if (known.length === 0) return empty ? 0 : null;
  return known.reduce((sum, value) => sum + value, 0);
}

function asNumber(value: string | number | null): number | null {
  if (value === null || value === "") return null;
  const parsed = typeof value === "number" ? value : Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function dayKey(date: Date): string {
  return `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`;
}
