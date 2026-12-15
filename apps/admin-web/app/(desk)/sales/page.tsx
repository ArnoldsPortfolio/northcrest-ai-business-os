"use client";

import { SalesDesk } from "@/features/sales/components/SalesDesk";
import { Skeleton } from "@/components/ui/skeleton";
import { Suspense } from "react";

export default function SalesPage() {
  return (
    <Suspense fallback={<Skeleton className="h-72" />}>
      <SalesDesk />
    </Suspense>
  );
}
