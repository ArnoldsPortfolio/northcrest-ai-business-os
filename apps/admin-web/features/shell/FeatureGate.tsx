"use client";

import { useSession } from "@/features/shell/session-context";
import { usePathname } from "next/navigation";
import { featureForPage } from "./nav";

const LABELS: Record<string, string> = {
  assistant: "Assistant",
  command_center: "Command Center",
  email: "Email",
  calendar: "Calendar",
  sales: "Sales",
  customers: "Customers",
  feedback: "Feedback",
  finance: "Finance",
  marketing: "Marketing",
  agents: "Agents",
  teammates: "Teammates",
  prototype_features: "this preview",
};

/** Direct links to a plan-gated page show a plain upgrade note instead of the screen. */
export function FeatureGate({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { session } = useSession();
  const feature = featureForPage(pathname);
  if (!feature || session.features[feature] !== false) return <>{children}</>;
  const name = LABELS[feature] || "This feature";
  return (
    <div className="mx-auto max-w-lg space-y-3 py-10">
      <h1 className="display text-3xl">{name} is not on this plan</h1>
      <p className="text-sm text-muted">
        This company is on the {planLabel(session.planTier)} plan. Ask North Crest to upgrade, or open a page that is included.
      </p>
    </div>
  );
}

function planLabel(tier: string): string {
  if (tier === "tier_1") return "Tier 1";
  if (tier === "tier_2") return "Tier 2";
  if (tier === "tier_3") return "Tier 3";
  return "Pilot";
}
