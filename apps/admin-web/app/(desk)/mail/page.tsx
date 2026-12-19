"use client";

import { MailScreen } from "@/features/mail/MailScreen";
import { Suspense } from "react";

export default function MailPage() {
  return (
    <Suspense fallback={<p className="text-sm text-muted">Loading email…</p>}>
      <MailScreen />
    </Suspense>
  );
}
