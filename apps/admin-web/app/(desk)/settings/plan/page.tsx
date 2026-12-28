"use client";

import { PlanBillingPanel } from "@/features/billing/PlanBillingPanel";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

function PlanSettings() {
  const params = useSearchParams();
  return (
    <div className="max-w-2xl space-y-4">
      <Link href="/settings" className="inline-flex min-h-10 items-center text-xs text-muted underline">
        Back to Settings
      </Link>
      <h1 className="display text-4xl">Plan and billing</h1>
      <PlanBillingPanel query={params.toString()} />
    </div>
  );
}

export default function PlanPage() {
  return (
    <Suspense>
      <PlanSettings />
    </Suspense>
  );
}
