"use client";

import { Skeleton } from "@/components/ui/skeleton";
import { CustomersScreen } from "@/features/customers/CustomersScreen";
import { Suspense } from "react";

export default function CustomersPage() {
  return (
    <Suspense fallback={<Skeleton className="h-72" />}>
      <CustomersScreen />
    </Suspense>
  );
}
