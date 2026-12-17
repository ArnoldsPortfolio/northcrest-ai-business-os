"use client";

import { LeadIntakePanel } from "@/features/intake/LeadIntakePanel";
import Link from "next/link";

export default function LeadIntakePage() {
  return (
    <div className="space-y-4">
      <Link href="/settings" className="text-xs text-muted underline">
        Back to Settings
      </Link>
      <LeadIntakePanel />
    </div>
  );
}
