export const PLANS = [
  { id: "tier_1", name: "Starter", detail: "Finance tools and higher usage caps." },
  { id: "tier_2", name: "Growth", detail: "Marketing and teammates, with more room." },
  { id: "tier_3", name: "Pro", detail: "Agents, with no usage caps." },
] as const;

const PAID = new Set<string>(PLANS.map((plan) => plan.id));

export type SubscriptionSnapshot = {
  plan_tier: string;
  subscription_status: string;
  stripe_customer: boolean;
  can_checkout: boolean;
  stripe_configured: boolean;
  prices_configured: Record<string, boolean>;
};

export function planFromQuery(params: URLSearchParams): string | null {
  const raw = (params.get("plan") || params.get("tier") || "").trim();
  return PAID.has(raw) ? raw : null;
}

export function planName(tier: string): string {
  return PLANS.find((plan) => plan.id === tier)?.name ?? "Pilot";
}

export function checkoutNote(params: URLSearchParams): string {
  if (params.get("checkout") === "success") return "Stripe is confirming the payment. This page shows the new plan once it arrives.";
  if (params.get("checkout") === "cancel") return "Checkout was canceled. You can choose a plan when you are ready.";
  return "";
}

export function statusNote(status: string): string {
  if (status === "past_due") return "The last payment failed. Open billing to update the card.";
  if (status === "incomplete") return "Checkout did not finish. You can try again.";
  if (status === "trialing") return "The trial is active.";
  if (status === "canceled") return "The subscription is canceled.";
  if (status === "unpaid") return "The subscription is unpaid.";
  if (status === "incomplete_expired") return "The last checkout expired.";
  if (status === "active") return "The subscription is active.";
  return "No subscription yet.";
}

export function readProblem(text: string): string {
  const raw = text.trim();
  if (!raw) return "Something went wrong. Try again in a minute.";
  try {
    const body = JSON.parse(raw) as { detail?: unknown };
    if (typeof body.detail === "string" && body.detail.trim()) return body.detail;
  } catch {
    return raw;
  }
  return raw;
}

export function requireStripeUrl(url: string): string {
  if (!url.startsWith("https://")) throw new Error("Stripe did not return a billing page.");
  return url;
}
