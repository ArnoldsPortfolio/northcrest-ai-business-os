// Year-end tax preparation from records already on file. It organizes figures for an accountant; it does not file anything
// and it is not tax advice. Revenue is counted when an invoice is fully paid (cash basis). Costs are approved expenses and supplier bills.
import type { Cost, CostRef } from "./finance";
import { costRef } from "./finance";
import type { Ref } from "./insights";
import type { Receivable } from "./types";

/** Placeholder. Confirm the reporting threshold with your accountant. */
export const VENDOR_WATCH_OVER = 600;

const round = (value: number) => Math.round(value * 100) / 100;
const sum = (values: number[]) => round(values.reduce((total, value) => total + value, 0));

export type TaxCategory = { category: string; total: number; refs: CostRef[] };
export type VendorTotal = { vendor: string; total: number; count: number; over: boolean; refs: CostRef[] };
export type TaxYear = {
  year: string;
  revenue: number;
  revenueRefs: Ref[];
  partial: number;
  categories: TaxCategory[];
  costs: number;
  profit: number;
  vendors: VendorTotal[];
};

export function taxYear(year: string, receivables: Receivable[], costs: Cost[]): TaxYear {
  const paid = receivables.filter((row) => row.state === "paid" && row.paidOn?.startsWith(year));
  const inYear = costs.filter((cost) => cost.date.startsWith(year));
  const byCategory = new Map<string, Cost[]>();
  const byVendor = new Map<string, Cost[]>();
  for (const cost of inYear) {
    byCategory.set(cost.category, [...(byCategory.get(cost.category) ?? []), cost]);
    const key = cost.vendor.trim() || "No name";
    byVendor.set(key, [...(byVendor.get(key) ?? []), cost]);
  }
  const categories = [...byCategory]
    .map(([category, rows]) => ({ category, total: sum(rows.map((row) => row.amount)), refs: rows.map(costRef) }))
    .sort((a, b) => b.total - a.total);
  const vendors = [...byVendor]
    .map(([vendor, rows]) => {
      const total = sum(rows.map((row) => row.amount));
      return { vendor, total, count: rows.length, over: total >= VENDOR_WATCH_OVER, refs: rows.map(costRef) };
    })
    .sort((a, b) => b.total - a.total);
  const revenue = sum(paid.map((row) => row.total));
  const total = sum(inYear.map((cost) => cost.amount));
  return {
    year,
    revenue,
    revenueRefs: paid.map((row) => ({
      kind: "customer" as const,
      id: row.id,
      label: `${row.number} ${row.customer}`.trim(),
      amount: row.total,
    })),
    partial: sum(receivables.filter((row) => row.state === "partially_paid").map((row) => row.paid)),
    categories,
    costs: total,
    profit: round(revenue - total),
    vendors,
  };
}

/** What to put aside, from a rate the owner types. Nothing is shown until they type one. */
export function setAside(profit: number, ratePct: number | null): number | null {
  if (ratePct === null || Number.isNaN(ratePct) || ratePct <= 0 || ratePct > 60) return null;
  return round((Math.max(0, profit) * ratePct) / 100);
}

const cell = (value: string | number) => `"${String(value).replace(/"/g, '""')}"`;

export function taxCsv(tax: TaxYear): string {
  const rows: (string | number)[][] = [
    ["Year", tax.year],
    ["Basis", "Revenue when an invoice is fully paid. Costs are approved expenses and supplier bills by the date spent or received."],
    [],
    ["Section", "Item", "Amount"],
    ["Revenue", "Collected on paid invoices", tax.revenue],
    ...tax.categories.map((row) => ["Costs", row.category, row.total]),
    ["Costs", "Total costs", tax.costs],
    ["Result", "Revenue minus costs", tax.profit],
    [],
    ["Vendor", "Paid or billed this year", "Over the reporting watch level"],
    ...tax.vendors.map((row) => [row.vendor, row.total, row.over ? `Yes, over ${VENDOR_WATCH_OVER}. Confirm with your accountant.` : "No"]),
  ];
  return rows.map((row) => row.map(cell).join(",")).join("\n");
}
