"use client";

import { AutoActivateSetting } from "@/features/assistant/components/AutoActivateSetting";
import { api } from "@/lib/api";
import { useEffect, useState } from "react";

export default function SettingsPage() {
  const [config, setConfig] = useState<Record<string, unknown> | null>(null);

  useEffect(() => {
    api<{ name: string; config: Record<string, unknown> }>("/v1/settings").then((row) => setConfig(row.config));
  }, []);

  return (
    <div className="max-w-2xl space-y-4">
      <h1 className="display text-4xl">Settings</h1>
      <AutoActivateSetting />
      <p className="rounded-2xl border border-ink/30 bg-[var(--card)] p-4 text-sm">
        Recording is off. Disclosure, consent, quiet-hours explanation, and deletion copy are placeholders for Arnold or counsel. They are
        not shown to customers as policy.
      </p>
      <pre className="overflow-auto rounded-3xl border border-line bg-[var(--card)] p-4 text-xs">{JSON.stringify(config, null, 2)}</pre>
    </div>
  );
}
