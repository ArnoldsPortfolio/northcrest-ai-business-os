"use client";

import { api } from "@/lib/api";
import { useCallback, useEffect, useState } from "react";

type Limits = {
  daily_token_limit: number | null;
  monthly_token_limit: number | null;
  monthly_email_limit: number | null;
  monthly_sms_limit: number | null;
};

type CompanyQuota = {
  tenant_id: string;
  name: string;
  slug: string;
  overrides: Limits;
  effective: {
    daily_token_limit: number;
    monthly_token_limit: number;
    monthly_email_limit: number;
    monthly_sms_limit: number;
  };
};

const FIELD = "min-h-10 w-full rounded-xl border border-line bg-[var(--card)] px-3 text-sm";
const LABELS: { key: keyof Limits; label: string }[] = [
  { key: "daily_token_limit", label: "Daily AI tokens" },
  { key: "monthly_token_limit", label: "Monthly AI tokens" },
  { key: "monthly_email_limit", label: "Monthly emails" },
  { key: "monthly_sms_limit", label: "Monthly texts" },
];

/** Platform admin: raise or lower one company's pilot caps without a redeploy. Empty means the default. */
export function QuotasScreen() {
  const [rows, setRows] = useState<CompanyQuota[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<{ companies: CompanyQuota[] }>("/v1/platform/quotas")
      .then((data) => {
        setRows(data.companies);
        setError("");
      })
      .catch(() => setError("Quotas are for the platform admin."));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="max-w-3xl space-y-4">
      <h1 className="display text-4xl">Company quotas</h1>
      <p className="text-sm text-muted">Leave a box empty to use the default. Zero means no cap for that company.</p>
      {error ? <p className="text-sm text-muted">{error}</p> : null}
      <ul className="space-y-3">
        {(rows ?? []).map((row) => (
          <QuotaCard key={row.tenant_id} row={row} onSaved={load} />
        ))}
      </ul>
    </div>
  );
}

function QuotaCard({ row, onSaved }: { row: CompanyQuota; onSaved: () => void }) {
  const [fields, setFields] = useState<Record<keyof Limits, string>>(asFields(row.overrides));
  const [pending, setPending] = useState(false);
  const [note, setNote] = useState("");

  async function save() {
    setPending(true);
    setNote("");
    try {
      await api(`/v1/platform/quotas/${row.tenant_id}`, { method: "PUT", body: JSON.stringify(asPayload(fields)) });
      onSaved();
      setNote("Saved.");
    } catch {
      setNote("Could not save those limits.");
    } finally {
      setPending(false);
    }
  }

  return (
    <li className="space-y-3 rounded-2xl border border-line glass-card p-4">
      <div>
        <p className="font-medium">{row.name}</p>
        <p className="text-sm text-muted">
          In force now: {row.effective.daily_token_limit} tokens a day, {row.effective.monthly_token_limit} a month,{" "}
          {row.effective.monthly_email_limit} emails, {row.effective.monthly_sms_limit} texts.
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        {LABELS.map((item) => (
          <label key={item.key} className="block text-sm">
            {item.label}
            <input
              className={`${FIELD} mt-1`}
              inputMode="numeric"
              value={fields[item.key]}
              onChange={(event) => setFields((current) => ({ ...current, [item.key]: event.target.value }))}
            />
          </label>
        ))}
      </div>
      <button
        type="button"
        disabled={pending}
        onClick={() => void save()}
        className="min-h-10 rounded-full bg-accent px-4 text-sm font-medium text-white disabled:opacity-60"
      >
        {pending ? "Saving…" : "Save limits"}
      </button>
      {note ? <p className="text-sm text-muted">{note}</p> : null}
    </li>
  );
}

function asFields(overrides: Limits): Record<keyof Limits, string> {
  return {
    daily_token_limit: overrides.daily_token_limit == null ? "" : String(overrides.daily_token_limit),
    monthly_token_limit: overrides.monthly_token_limit == null ? "" : String(overrides.monthly_token_limit),
    monthly_email_limit: overrides.monthly_email_limit == null ? "" : String(overrides.monthly_email_limit),
    monthly_sms_limit: overrides.monthly_sms_limit == null ? "" : String(overrides.monthly_sms_limit),
  };
}

function asPayload(fields: Record<keyof Limits, string>): Limits {
  return {
    daily_token_limit: parseLimit(fields.daily_token_limit),
    monthly_token_limit: parseLimit(fields.monthly_token_limit),
    monthly_email_limit: parseLimit(fields.monthly_email_limit),
    monthly_sms_limit: parseLimit(fields.monthly_sms_limit),
  };
}

function parseLimit(value: string): number | null {
  const trimmed = value.trim();
  if (!trimmed) return null;
  return Number(trimmed);
}
