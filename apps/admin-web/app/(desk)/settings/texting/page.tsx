"use client";

import { TextingPanel } from "@/features/intake/TextingPanel";
import Link from "next/link";

export default function TextingPage() {
  return (
    <div className="space-y-4">
      <Link href="/settings" className="text-xs text-muted underline">
        Back to Settings
      </Link>
      <TextingPanel />
    </div>
  );
}
