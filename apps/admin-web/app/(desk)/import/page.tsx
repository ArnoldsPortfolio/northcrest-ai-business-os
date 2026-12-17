"use client";

import { ImportWizard } from "@/features/migrate/ImportWizard";
import Link from "next/link";

export default function ImportPage() {
  return (
    <div className="space-y-4">
      <Link href="/settings" className="text-xs text-muted underline">
        Back to Settings
      </Link>
      <ImportWizard />
    </div>
  );
}
