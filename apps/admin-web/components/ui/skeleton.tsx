import { cn } from "@/lib/utils";
import type * as React from "react";

export function Skeleton({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div aria-hidden className={cn("animate-pulse rounded-2xl bg-white/[0.06]", className)} {...props} />;
}
