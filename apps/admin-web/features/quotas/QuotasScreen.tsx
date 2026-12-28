"use client";

import { api } from "@/lib/api";
import { useCallback, useEffect, useState } from "react";

type Limits = {
  daily_token_limit: number | null;
  monthly_token_limit: number | null;
  monthly_email_limit: number | null;
  monthly_sms_limit: number | null;
  monthly_voice_minute_limit: number | null;
};

type FeatureKey =
  | "assistant"
  | "command_center"
  | "email"
  | "calendar"
  | "sales"
  | "customers"
  | "feedback"
  | "finance"
  | "marketing"
  | "agents"
  | "teammates"
  | "prototype_features";

type CompanyQuota = {
  tenant_id: string;
  name: string;
  slug: string;
  plan_tier: string;
  feature_overrides: Partial<Record<FeatureKey, boolean>>;
  features: Record<FeatureKey, boolean>;
  overrides: Limits;
  effective: {
    daily_token_limit: number;
    monthly_token_limit: number;
    monthly_email_limit: number;
    monthly_sms_limit: number;
    monthly_voice_minute_limit: number;
  };
};

const FIELD = "min-h-10 w-full rounded-xl border border-line bg-[var(--card)] px-3 text-sm";
const LABELS: { key: keyof Limits; label: string }[] = [
  { key: "daily_token_limit", label: "Daily AI tokens" },
  { key: "monthly_token_limit", label: "Monthly AI tokens" },
  { key: "monthly_email_limit", label: "Monthly emails" },
  { key: "monthly_sms_limit", label: "Monthly texts" },
  { key: "monthly_voice_minute_limit", label: "Monthly voice minutes" },
];
const FEATURES: { key: FeatureKey; label: string }[] = [
  { key: "assistant", label: "Assistant" },
  { key: "command_center", label: "Command Center" },
  { key: "email", label: "Email" },
  { key: "calendar", label: "Calendar" },
  { key: "sales", label: "Sales" },
  { key: "customers", label: "Customers" },
  { key: "feedback", label: "Feedback" },
  { key: "finance", label: "Finance" },
  { key: "marketing", label: "Marketing" },
  { key: "agents", label: "Agents" },
  { key: "teammates", label: "Teammates" },
  { key: "prototype_features", label: "Prototype features" },
];
const TIERS = [
  { value: "pilot", label: "Pilot" },
  { value: "tier_1", label: "Tier 1" },
  { value: "tier_2", label: "Tier 2" },
  { value: "tier_3", label: "Tier 3" },
];

/** Platform admin: change one company's plan, feature flags, and caps without a redeploy. */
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
      <p className="text-sm text-muted">
        Set the plan, turn a feature on or off for one company, and leave a limit box empty to use the plan default. Zero means no cap.
      </p>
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
  const [plan, setPlan] = useState(row.plan_tier || "pilot");
  const [flags, setFlags] = useState<Record<FeatureKey, string>>(asFlags(row.feature_overrides));
  const [pending, setPending] = useState(false);
  const [note, setNote] = useState("");

  async function save() {
    setPending(true);
    setNote("");
    try {
      await api(`/v1/platform/quotas/${row.tenant_id}`, {
        method: "PUT",
        body: JSON.stringify({ ...asPayload(fields), plan_tier: plan, feature_overrides: asFlagPayload(flags) }),
      });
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
          Plan {planLabel(row.plan_tier)}. In force now: {row.effective.daily_token_limit} tokens a day, {row.effective.monthly_token_limit}{" "}
          a month, {row.effective.monthly_email_limit} emails, {row.effective.monthly_sms_limit} texts,{" "}
          {row.effective.monthly_voice_minute_limit} voice minutes.
        </p>
      </div>
      <label className="block text-sm">
        Plan
        <select className={`${FIELD} mt-1`} value={plan} onChange={(event) => setPlan(event.target.value)}>
          {TIERS.map((tier) => (
            <option key={tier.value} value={tier.value}>
              {tier.label}
            </option>
          ))}
        </select>
      </label>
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
      <div className="grid gap-3 sm:grid-cols-2">
        {FEATURES.map((item) => (
          <label key={item.key} className="block text-sm">
            {item.label}
            <select
              className={`${FIELD} mt-1`}
              value={flags[item.key]}
              onChange={(event) => setFlags((current) => ({ ...current, [item.key]: event.target.value }))}
            >
              <option value="">Plan default ({row.features[item.key] ? "on" : "off"})</option>
              <option value="on">On</option>
              <option value="off">Off</option>
            </select>
          </label>
        ))}
      </div>
      <button
        type="button"
        disabled={pending}
        onClick={() => void save()}
        className="min-h-10 rounded-full bg-accent-strong px-4 text-sm font-medium text-white disabled:opacity-60"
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
    monthly_voice_minute_limit: overrides.monthly_voice_minute_limit == null ? "" : String(overrides.monthly_voice_minute_limit),
  };
}

function asPayload(fields: Record<keyof Limits, string>): Limits {
  return {
    daily_token_limit: parseLimit(fields.daily_token_limit),
    monthly_token_limit: parseLimit(fields.monthly_token_limit),
    monthly_email_limit: parseLimit(fields.monthly_email_limit),
    monthly_sms_limit: parseLimit(fields.monthly_sms_limit),
    monthly_voice_minute_limit: parseLimit(fields.monthly_voice_minute_limit),
  };
}

function asFlags(overrides: Partial<Record<FeatureKey, boolean>>): Record<FeatureKey, string> {
  const next = {} as Record<FeatureKey, string>;
  for (const item of FEATURES) {
    const value = overrides[item.key];
    next[item.key] = value == null ? "" : value ? "on" : "off";
  }
  return next;
}

function asFlagPayload(flags: Record<FeatureKey, string>): Partial<Record<FeatureKey, boolean | null>> {
  const payload: Partial<Record<FeatureKey, boolean | null>> = {};
  for (const item of FEATURES) {
    const value = flags[item.key];
    payload[item.key] = value === "on" ? true : value === "off" ? false : null;
  }
  return payload;
}

function parseLimit(value: string): number | null {
  const trimmed = value.trim();
  if (!trimmed) return null;
  return Number(trimmed);
}

function planLabel(tier: string): string {
  return TIERS.find((item) => item.value === tier)?.label ?? "Pilot";
}
