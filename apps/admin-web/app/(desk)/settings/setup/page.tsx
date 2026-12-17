"use client";

import { SetupChecklist } from "@/features/setup/SetupChecklist";
import Link from "next/link";

export default function SetupPage() {
  return (
    <div className="space-y-4">
      <Link href="/settings" className="text-xs text-muted underline">
        Back to Settings
      </Link>
      <SetupChecklist />
    </div>
  );
}
