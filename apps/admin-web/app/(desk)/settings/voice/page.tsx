"use client";

import { VoicePanel } from "@/features/intake/VoicePanel";
import Link from "next/link";

export default function VoicePage() {
  return (
    <div className="space-y-4">
      <Link href="/settings" className="text-xs text-muted underline">
        Back to Settings
      </Link>
      <VoicePanel />
    </div>
  );
}
