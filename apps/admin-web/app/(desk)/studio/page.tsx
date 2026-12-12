"use client";

import { Skeleton } from "@/components/ui/skeleton";
import { FlowStudio } from "@/features/flow/components/FlowStudio";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

function StudioRoute() {
  const params = useSearchParams();
  return <FlowStudio initialNode={params.get("node")} />;
}

export default function StudioPage() {
  return (
    <Suspense fallback={<Skeleton className="h-[480px] rounded-3xl" />}>
      <StudioRoute />
    </Suspense>
  );
}
