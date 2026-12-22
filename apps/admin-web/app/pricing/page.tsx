import { PricingScreen } from "@/features/pricing/components/PricingScreen";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Pricing",
  description: "Flat monthly pricing for North Crest. Unlimited seats, month to month, one legal entity per company.",
};

export default function PricingPage() {
  return <PricingScreen />;
}
