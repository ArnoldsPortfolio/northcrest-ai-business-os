import { cn } from "@/lib/utils";
import { type VariantProps, cva } from "class-variance-authority";
import type * as React from "react";

/** Fill and outline carry the meaning too, so it still reads without color. */
const badgeVariants = cva("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium", {
  variants: {
    tone: {
      neutral: "bg-ink/5 text-muted",
      good: "border border-ink/25 text-ink",
      warn: "border border-dashed border-ink/50 bg-ink/5 text-ink",
      bad: "bg-accent-strong text-white",
      info: "bg-ink/10 text-ink",
    },
  },
  defaultVariants: { tone: "neutral" },
});

export function Badge({ className, tone, ...props }: React.HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />;
}
