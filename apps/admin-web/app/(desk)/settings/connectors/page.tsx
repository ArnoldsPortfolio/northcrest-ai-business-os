"use client";

import { ConnectorsPanel } from "@/features/connectors/ConnectorsPanel";
import Link from "next/link";

export default function ConnectorsPage() {
  return (
    <div className="space-y-4">
      <Link href="/settings" className="inline-flex min-h-10 items-center text-xs text-muted underline">
        Back to Settings
      </Link>
      <ConnectorsPanel />
    </div>
  );
}
