import type { FunnelBlock } from "./types";

const TIERS = [
  { key: "pilot", label: "Pilot" },
  { key: "tier_1", label: "Tier 1" },
  { key: "tier_2", label: "Tier 2" },
  { key: "tier_3", label: "Tier 3" },
];

export function FunnelSection({ funnel }: { funnel: FunnelBlock }) {
  return (
    <section className="space-y-3 rounded-2xl border border-line glass-card p-4">
      <h2 className="text-lg font-medium">Signup funnel and tier quotas</h2>
      <ul className="grid gap-2 sm:grid-cols-4">
        {TIERS.map((tier) => (
          <li key={tier.key} className="rounded-xl border border-line px-3 py-2">
            <p className="text-sm text-muted">{tier.label}</p>
            <p className="text-xl font-medium">{funnel.tenants_by_tier[tier.key] ?? 0}</p>
          </li>
        ))}
      </ul>
      <p className="text-sm text-muted">
        This month: {funnel.usage.tokens_month} AI tokens, {funnel.usage.emails_month} emails, {funnel.usage.sms_month} texts,{" "}
        {funnel.usage.voice_minutes_month} voice minutes. Today: {funnel.usage.tokens_today} tokens.
      </p>
      <RecentSignups rows={funnel.recent_signups} />
      <UsageTable companies={funnel.usage.companies} />
    </section>
  );
}

function RecentSignups({ rows }: { rows: FunnelBlock["recent_signups"] }) {
  if (!rows.length) return <p className="text-sm text-muted">No companies yet.</p>;
  return (
    <div>
      <h3 className="text-sm font-medium">Recent signups</h3>
      <ul className="mt-2 space-y-1 text-sm">
        {rows.map((row) => (
          <li key={row.slug}>
            {row.name} · {row.plan_tier} · {row.created_at}
          </li>
        ))}
      </ul>
    </div>
  );
}

function UsageTable({ companies }: { companies: FunnelBlock["usage"]["companies"] }) {
  if (!companies.length) return null;
  return (
    <div className="overflow-x-auto">
      <h3 className="text-sm font-medium">Usage against caps</h3>
      <table className="mt-2 w-full text-left text-sm">
        <thead>
          <tr className="text-muted">
            <th className="py-1 pr-3 font-medium">Company</th>
            <th className="py-1 pr-3 font-medium">Plan</th>
            <th className="py-1 pr-3 font-medium">Tokens today</th>
            <th className="py-1 pr-3 font-medium">Tokens month</th>
            <th className="py-1 pr-3 font-medium">Emails</th>
            <th className="py-1 pr-3 font-medium">Texts</th>
            <th className="py-1 font-medium">Voice minutes</th>
          </tr>
        </thead>
        <tbody>
          {companies.map((row) => (
            <tr key={row.name} className="border-t border-line">
              <td className="py-1 pr-3">{row.name}</td>
              <td className="py-1 pr-3">{row.plan_tier}</td>
              <td className="py-1 pr-3">
                {row.tokens_today} / {capLabel(row.caps.daily_token_limit)}
              </td>
              <td className="py-1 pr-3">
                {row.tokens_month} / {capLabel(row.caps.monthly_token_limit)}
              </td>
              <td className="py-1 pr-3">
                {row.emails_month} / {capLabel(row.caps.monthly_email_limit)}
              </td>
              <td className="py-1 pr-3">
                {row.sms_month} / {capLabel(row.caps.monthly_sms_limit)}
              </td>
              <td className="py-1">
                {row.voice_minutes_month} / {capLabel(row.caps.monthly_voice_minute_limit)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function capLabel(limit: number): string {
  return limit === 0 ? "no cap" : String(limit);
}
