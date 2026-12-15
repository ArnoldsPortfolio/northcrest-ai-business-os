"use client";

import { Shell } from "@/components/shell";
import { FirstRunGate } from "@/features/onboarding/components/FirstRunGate";

export default function DeskLayout({ children }: { children: React.ReactNode }) {
  return (
    <Shell>
      <FirstRunGate>{children}</FirstRunGate>
    </Shell>
  );
}
