"use client";

import { DepartmentSettings } from "@/features/agents-desk/DepartmentSettings";
import { AutoActivateSetting } from "@/features/assistant/components/AutoActivateSetting";
import { canManageDispatch } from "@/features/dispatch/access";
import { CalendarTabsSetting } from "@/features/dispatch/components/CalendarTabsSetting";
import { GovernancePanel } from "@/features/governance/GovernancePanel";
import { useSession } from "@/features/shell/session-context";
import { TeamSettings } from "@/features/team/components/TeamSettings";
import { api } from "@/lib/api";
import { useCallback, useEffect, useState } from "react";

export default function SettingsPage() {
  const { session } = useSession();
  const [config, setConfig] = useState<Record<string, unknown> | null>(null);
  const manage = canManageDispatch(session.role);
  const load = useCallback(() => {
    api<{ name: string; config: Record<string, unknown> }>("/v1/settings").then((row) => setConfig(row.config));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="max-w-2xl space-y-4">
      <h1 className="display text-4xl">Settings</h1>
      <AutoActivateSetting />
      <DepartmentSettings />
      <p className="rounded-2xl border border-ink/30 bg-[var(--card)] p-4 text-sm">
        Recording is off. Disclosure, consent, quiet-hours explanation, and deletion copy are placeholders for Arnold or counsel. They are
        not shown to customers as policy.
      </p>
      <CalendarTabsSetting onSaved={load} />
      {manage ? (
        <pre className="overflow-auto rounded-3xl border border-line bg-[var(--card)] p-4 text-xs">{JSON.stringify(config, null, 2)}</pre>
      ) : null}
      <TeamSettings />
      <GovernancePanel />
    </div>
  );
}
