const CATEGORY: Record<string, string> = {
  urgent: "Urgent",
  complaint: "Unhappy customer",
  billing: "Billing",
  quote: "Quote request",
  scheduling: "Scheduling",
  general: "General",
};

export function categoryLabel(category: string): string {
  return CATEGORY[category] ?? "General";
}

export function money(value: number): string {
  return value.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
}

export function agingRows(aging: Record<string, number>): { label: string; amount: number }[] {
  const order: [string, string][] = [
    ["current", "Not due yet"],
    ["1-30", "1 to 30 days late"],
    ["31-60", "31 to 60 days late"],
    ["60+", "Over 60 days late"],
  ];
  return order.map(([key, label]) => ({ label, amount: aging[key] ?? 0 }));
}

export function renewalLabel(daysLeft: number): string {
  if (daysLeft <= 0) return "Renews today";
  return daysLeft === 1 ? "Renews tomorrow" : `Renews in ${daysLeft} days`;
}
