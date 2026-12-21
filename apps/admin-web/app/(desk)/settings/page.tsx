"use client";

import { ChangePassword } from "@/features/account/ChangePassword";
import { DepartmentSettings } from "@/features/agents-desk/DepartmentSettings";
import { canManageDispatch } from "@/features/dispatch/access";
import { CalendarTabsSetting } from "@/features/dispatch/components/CalendarTabsSetting";
import { GovernancePanel } from "@/features/governance/GovernancePanel";
import { PhoneNotifications } from "@/features/native/PhoneNotifications";
import { AutomationScheduleForm } from "@/features/settings/AutomationScheduleForm";
import { useSession } from "@/features/shell/session-context";
import { TeamSettings } from "@/features/team/components/TeamSettings";
import { api } from "@/lib/api";
import Link from "next/link";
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
      <Link
        href="/settings/plan"
        className="glass-tile flex items-center justify-between gap-3 rounded-3xl p-5 transition-transform duration-200 hover:-translate-y-0.5"
      >
        <span>
          <span className="block text-base font-medium text-ink">Plan and billing</span>
          <span className="block text-sm text-muted">Choose Starter, Growth, or Pro, or manage the card on file.</span>
        </span>
        <span aria-hidden className="text-muted">
          →
        </span>
      </Link>
      <Link
        href="/settings/connectors"
        className="glass-tile flex items-center justify-between gap-3 rounded-3xl p-5 transition-transform duration-200 hover:-translate-y-0.5"
      >
        <span>
          <span className="block text-base font-medium text-ink">Connectors</span>
          <span className="block text-sm text-muted">Bring tools like HubSpot, Slack and Google Calendar into the app.</span>
        </span>
        <span aria-hidden className="text-muted">
          →
        </span>
      </Link>
      <Link
        href="/settings/lead-intake"
        className="glass-tile flex items-center justify-between gap-3 rounded-3xl p-5 transition-transform duration-200 hover:-translate-y-0.5"
      >
        <span>
          <span className="block text-base font-medium text-ink">Lead sources</span>
          <span className="block text-sm text-muted">Where new leads come from: web forms, Zapier and Meta lead ads.</span>
        </span>
        <span aria-hidden className="text-muted">
          →
        </span>
      </Link>
      <Link
        href="/settings/texting"
        className="glass-tile flex items-center justify-between gap-3 rounded-3xl p-5 transition-transform duration-200 hover:-translate-y-0.5"
      >
        <span>
          <span className="block text-base font-medium text-ink">Texting</span>
          <span className="block text-sm text-muted">Automatic and manual texts to leads, quiet hours and opt-outs.</span>
        </span>
        <span aria-hidden className="text-muted">
          →
        </span>
      </Link>
      <Link
        href="/settings/voice"
        className="glass-tile flex items-center justify-between gap-3 rounded-3xl p-5 transition-transform duration-200 hover:-translate-y-0.5"
      >
        <span>
          <span className="block text-base font-medium text-ink">Phone receptionist</span>
          <span className="block text-sm text-muted">Answers calls, saves callers as leads, connects a live person.</span>
        </span>
        <span aria-hidden className="text-muted">
          →
        </span>
      </Link>
      <Link
        href="/settings/setup"
        className="glass-tile flex items-center justify-between gap-3 rounded-3xl p-5 transition-transform duration-200 hover:-translate-y-0.5"
      >
        <span>
          <span className="block text-base font-medium text-ink">Connect your accounts</span>
          <span className="block text-sm text-muted">What texting, Meta lead ads and HubSpot still need, checked live.</span>
        </span>
        <span aria-hidden className="text-muted">
          →
        </span>
      </Link>
      <Link
        href="/import"
        className="glass-tile flex items-center justify-between gap-3 rounded-3xl p-5 transition-transform duration-200 hover:-translate-y-0.5"
      >
        <span>
          <span className="block text-base font-medium text-ink">Import your data</span>
          <span className="block text-sm text-muted">
            Bring contacts, leads and visits from your old CRM or spreadsheets in three steps.
          </span>
        </span>
        <span aria-hidden className="text-muted">
          →
        </span>
      </Link>
      {session.role === "owner" ? (
        <a
          href="/api/backend/v1/insights/export"
          download
          className="glass-tile flex items-center justify-between gap-3 rounded-3xl p-5 transition-transform duration-200 hover:-translate-y-0.5"
        >
          <span>
            <span className="block text-base font-medium text-ink">Download my data</span>
            <span className="block text-sm text-muted">
              One ZIP of spreadsheets with your contacts, leads, jobs, invoices and payments.
            </span>
          </span>
          <span aria-hidden className="text-muted">
            ↓
          </span>
        </a>
      ) : null}
      <ChangePassword />
      <AutomationScheduleForm />
      <PhoneNotifications />
      <DepartmentSettings />
      <p className="rounded-2xl border border-ink/30 glass-card p-4 text-sm">
        Recording is off. Disclosure, consent, quiet-hours explanation, and deletion copy are placeholders for Arnold or counsel. They are
        not shown to customers as policy.
      </p>
      <CalendarTabsSetting onSaved={load} />
      {manage ? (
        <pre className="overflow-auto rounded-3xl border border-line glass-card p-4 text-xs">{JSON.stringify(config, null, 2)}</pre>
      ) : null}
      <TeamSettings />
      <GovernancePanel />
    </div>
  );
}
