import type { DayPoint } from "./chart";

export type MetaAccount = { id: string; name: string; currency: string };

export type MetaStatus = {
  configured: boolean;
  connected: boolean;
  accounts?: MetaAccount[];
  account?: MetaAccount | null;
  channel?: string;
  last_synced_at?: string | null;
  sync_error?: string;
  expired?: boolean;
};

export type MetaCampaign = {
  campaign_id: string;
  name: string;
  spend: string;
  impressions: number;
  clicks: number;
  leads: number;
  ctr: string | null;
  cost_per_lead: string | null;
};

export type MetaReport = {
  days: number;
  currency: string;
  channel: string;
  connected: boolean;
  last_synced_at: string | null;
  totals: { spend: string; impressions: number; clicks: number; leads: number; ctr: string | null; cost_per_lead: string | null };
  campaigns: MetaCampaign[];
  daily: DayPoint[];
  ratios: { campaign: string; spend: string; leads: number; cost_per_lead: string | null; cac: string | null; roas: string | null }[];
};

export const RANGES = [7, 14, 30, 90] as const;

/** Money in the ad account's own currency. Falls back to a plain number when the currency code is missing or not recognised. */
export function adMoney(amount: string | null, currency: string): string {
  if (amount === null) return "—";
  const value = Number(amount);
  if (!Number.isFinite(value)) return "—";
  try {
    return new Intl.NumberFormat("en-US", { style: "currency", currency: currency || "USD" }).format(value);
  } catch {
    return value.toFixed(2);
  }
}

export function adPercent(value: string | null): string {
  return value === null ? "—" : `${value}%`;
}

export function adCount(value: number): string {
  return new Intl.NumberFormat("en-US").format(value);
}

/** What the page says after Meta sends the person back. */
export function returnNotice(result: string | null): string {
  if (result === "connected") return "Meta ads connected. Results are loading.";
  if (result === "cancelled") return "Meta ads was not connected. You can try again any time.";
  if (result === "failed") return "Meta ads could not be connected. Try again, or check the setup steps.";
  return "";
}

/** When results were last pulled, in words. */
export function syncedLabel(when: string | null | undefined, now: Date = new Date()): string {
  if (!when) return "not pulled yet";
  const minutes = Math.floor((now.getTime() - new Date(when).getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return `${Math.round(hours / 24)} d ago`;
}

/** Cost per lead from the app's own Sales leads, for one campaign name, when the spend row matches. */
export function salesCostPerLead(report: MetaReport, campaignName: string): string | null {
  const line = report.ratios.find((item) => item.campaign === campaignName.trim().toLowerCase());
  return line?.cost_per_lead ?? null;
}
