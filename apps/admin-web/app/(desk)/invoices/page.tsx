import { BillingScreen } from "@/features/invoicing/components/BillingScreen";
import { Suspense } from "react";

export default function InvoicesPage() {
  return (
    <Suspense>
      <BillingScreen />
    </Suspense>
  );
}
