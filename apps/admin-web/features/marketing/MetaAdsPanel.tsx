"use client";

import { api } from "@/lib/api";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { MetaCharts } from "./MetaCharts";
import {
  type MetaReport,
  type MetaStatus,
  RANGES,
  adCount,
  adMoney,
  adPercent,
  returnNotice,
  salesCostPerLead,
  syncedLabel,
} from "./metaAds";

const BOX = "rounded-xl border border-ink/25 bg-transparent px-3 py-2 text-sm text-ink";
const BUTTON = "rounded-xl bg-accent-strong px-4 py-2 text-sm font-bold text-white disabled:opacity-40";
const QUIET = "rounded-xl border border-ink/25 px-3 py-2 text-sm font-medium text-ink disabled:opacity-40";

function detail(reason: unknown, fallback: string): string {
  if (!(reason instanceof Error)) return fallback;
  try {
    const parsed = JSON.parse(reason.message) as { detail?: string };
    return parsed.detail || fallback;
  } catch {
    return fallback;
  }
}

/** Spend, clicks and leads per Meta campaign. Read only: the app never changes anything in the ad account. */
export function MetaAdsPanel({ canManage = true }: { canManage?: boolean }) {
  const params = useSearchParams();
  const [status, setStatus] = useState<MetaStatus | null>(null);
  const [report, setReport] = useState<MetaReport | null>(null);
  const [days, setDays] = useState<number>(30);
  const [note, setNote] = useState(returnNotice(params.get("metaads")));
  const [busy, setBusy] = useState(false);
  const [account, setAccount] = useState("");
  const [channel, setChannel] = useState("meta");

  const load = useCallback(async () => {
    try {
      const next = await api<MetaStatus>("/v1/ads/meta/status");
      setStatus(next);
      setChannel(next.channel || "meta");
      setAccount(next.account?.id || next.accounts?.[0]?.id || "");
      if (next.connected && next.account) setReport(await api<MetaReport>(`/v1/ads/meta/report?days=${days}`));
      else setReport(null);
    } catch {
      setNote("We could not reach Meta ads just now. Everything else still works. Try again in a minute.");
    }
  }, [days]);
  useEffect(() => {
    void load();
  }, [load]);

  async function run(path: string, method: string, body?: unknown, done = "") {
    setBusy(true);
    setNote("");
    try {
      await api(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });
      if (done) setNote(done);
    } catch (reason) {
      setNote(detail(reason, "That did not work. Try again in a minute."));
    } finally {
      setBusy(false);
      await load();
    }
  }

  async function connect() {
    setBusy(true);
    setNote("");
    try {
      const result = await api<{ url: string }>("/v1/ads/meta/start", { method: "POST", body: "{}" });
      window.location.assign(result.url);
    } catch (reason) {
      setNote(detail(reason, "Meta ads could not be started."));
      setBusy(false);
    }
  }

  if (!status) {
    return (
      <section aria-label="Meta ads" className="space-y-3">
        <h2 className="text-lg font-bold text-ink">Meta ads</h2>
        <p className="text-sm text-muted">{note || "Loading Meta ads..."}</p>
        <EmptyDashboard />
      </section>
    );
  }
  const currency = report?.currency ?? status.account?.currency ?? "";
  return (
    <section aria-label="Meta ads" className="space-y-3">
      <h2 className="text-lg font-bold text-ink">Meta ads</h2>
      <p className="text-sm text-muted">
        Spend, clicks and leads for each Facebook and Instagram campaign. Read only: nothing is ever changed in your ad account.
      </p>
      {note ? <output className="block rounded-xl border border-ink/25 px-3 py-2 text-sm font-medium text-ink">{note}</output> : null}
      {status.connected && (status.sync_error || status.expired) ? (
        <p role="alert" className="rounded-xl border border-dashed border-ink/50 px-3 py-2 text-sm text-ink">
          {status.expired ? "The Meta sign-in ended. Connect Meta ads again." : status.sync_error}
        </p>
      ) : null}

      {!status.connected ? (
        <div className="space-y-2">
          {status.configured ? null : (
            <p className="text-sm text-muted">Meta ads is not set up for this app yet. An owner can finish it under Settings, Setup.</p>
          )}
          {canManage ? (
            <button type="button" className={BUTTON} disabled={busy || !status.configured} onClick={connect}>
              Connect Meta ads
            </button>
          ) : null}
          <p className="text-xs text-muted">
            Asks Meta only for permission to read ad results (ads_read). [Placeholder: counsel to review this consent wording]
          </p>
          <EmptyDashboard />
        </div>
      ) : null}

      {status.connected && !status.account ? (
        <div className="flex flex-wrap items-end gap-2">
          <label className="block text-sm text-ink">
            Ad account
            <select className={`${BOX} mt-1 block`} value={account} onChange={(event) => setAccount(event.target.value)}>
              {(status.accounts ?? []).map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name} ({item.currency})
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            className={BUTTON}
            disabled={busy || !account || !canManage}
            onClick={() => run("/v1/ads/meta/account", "POST", { account_id: account, channel }, "Saved. Meta results are loading.")}
          >
            Use this account
          </button>
          {(status.accounts ?? []).length === 0 ? (
            <p className="text-sm text-muted">Meta shared no ad accounts. Connect again with an account that can see ads.</p>
          ) : null}
        </div>
      ) : null}

      {status.connected && status.account ? (
        <>
          <div className="flex flex-wrap items-center gap-2 text-sm text-ink">
            <span>
              {status.account.name} · pulled {syncedLabel(status.last_synced_at)}
            </span>
            <label className="flex items-center gap-1">
              Last
              <select className={BOX} value={days} onChange={(event) => setDays(Number(event.target.value))} aria-label="Date range">
                {RANGES.map((range) => (
                  <option key={range} value={range}>
                    {range} days
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              className={QUIET}
              disabled={busy}
              onClick={() => run("/v1/ads/meta/sync", "POST", {}, "Meta results updated.")}
            >
              Pull now
            </button>
            {canManage ? (
              <button
                type="button"
                className={QUIET}
                disabled={busy}
                onClick={() => run("/v1/ads/meta/disconnect", "POST", {}, "Meta ads disconnected.")}
              >
                Disconnect
              </button>
            ) : null}
          </div>
          {canManage ? (
            <div className="flex flex-wrap items-end gap-2">
              <label className="block text-sm text-ink">
                Lead source name
                <input className={`${BOX} mt-1 block`} value={channel} onChange={(event) => setChannel(event.target.value)} />
              </label>
              <button
                type="button"
                className={QUIET}
                disabled={busy || !channel.trim() || channel.trim().toLowerCase() === status.channel}
                onClick={() => run("/v1/ads/meta/account", "POST", { account_id: status.account?.id ?? "", channel }, "Saved.")}
              >
                Save
              </button>
              <p className="max-w-md text-xs text-muted">
                Spend is filed under this name so Sales can work out cost per lead. Use the same name your Meta lead source has.
              </p>
            </div>
          ) : null}
          {report ? <ReportTable report={report} currency={currency} /> : null}
        </>
      ) : null}
    </section>
  );
}

const EMPTY_TILES = ["Spend", "Clicks", "Click rate", "Leads (Meta)", "Cost per lead"];
const EMPTY_CHARTS = ["Spend", "Leads", "Clicks", "Impressions"];

/** The dashboard's shape before any ad results exist, so it is clear where the numbers and charts will appear. */
function EmptyDashboard() {
  return (
    <div className="space-y-2 opacity-60" aria-label="Meta ads dashboard preview">
      <dl className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        {EMPTY_TILES.map((label) => (
          <div key={label} className="rounded-2xl border border-dashed border-ink/25 px-3 py-2">
            <dt className="text-xs text-muted">{label}</dt>
            <dd className="text-base font-bold text-ink">—</dd>
          </div>
        ))}
      </dl>
      <div className="grid gap-3 sm:grid-cols-2">
        {EMPTY_CHARTS.map((label) => (
          <div key={label} className="rounded-2xl border border-dashed border-ink/25 px-3 py-6 text-center">
            <p className="text-sm font-medium text-ink">{label} per day</p>
            <p className="text-xs text-muted">Shows here once Meta results are pulled.</p>
          </div>
        ))}
      </div>
    </div>
  );
}

function ReportTable({ report, currency }: { report: MetaReport; currency: string }) {
  const totals = report.totals;
  if (report.campaigns.length === 0) {
    return <p className="text-sm text-muted">No ad results in the last {report.days} days.</p>;
  }
  return (
    <div className="space-y-2">
      <MetaCharts daily={report.daily} currency={currency} />
      <dl className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        {[
          ["Spend", adMoney(totals.spend, currency)],
          ["Clicks", adCount(totals.clicks)],
          ["Click rate", adPercent(totals.ctr)],
          ["Leads (Meta)", adCount(totals.leads)],
          ["Cost per lead", adMoney(totals.cost_per_lead, currency)],
        ].map(([label, value]) => (
          <div key={label} className="rounded-2xl border border-ink/15 px-3 py-2">
            <dt className="text-xs text-muted">{label}</dt>
            <dd className="text-base font-bold text-ink">{value}</dd>
          </div>
        ))}
      </dl>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm text-ink">
          <caption className="sr-only">Meta campaigns, last {report.days} days</caption>
          <thead className="text-xs text-muted">
            <tr>
              <th className="py-1 pr-3 font-medium">Campaign</th>
              <th className="py-1 pr-3 text-right font-medium">Spend</th>
              <th className="py-1 pr-3 text-right font-medium">Impressions</th>
              <th className="py-1 pr-3 text-right font-medium">Clicks</th>
              <th className="py-1 pr-3 text-right font-medium">Click rate</th>
              <th className="py-1 pr-3 text-right font-medium">Leads (Meta)</th>
              <th className="py-1 pr-3 text-right font-medium">Cost per lead</th>
              <th className="py-1 text-right font-medium">Per lead in Sales</th>
            </tr>
          </thead>
          <tbody>
            {report.campaigns.map((row) => (
              <tr key={row.campaign_id} className="border-t border-ink/10">
                <td className="py-1.5 pr-3">{row.name}</td>
                <td className="py-1.5 pr-3 text-right">{adMoney(row.spend, currency)}</td>
                <td className="py-1.5 pr-3 text-right">{adCount(row.impressions)}</td>
                <td className="py-1.5 pr-3 text-right">{adCount(row.clicks)}</td>
                <td className="py-1.5 pr-3 text-right">{adPercent(row.ctr)}</td>
                <td className="py-1.5 pr-3 text-right">{adCount(row.leads)}</td>
                <td className="py-1.5 pr-3 text-right">{adMoney(row.cost_per_lead, currency)}</td>
                <td className="py-1.5 text-right">{adMoney(salesCostPerLead(report, row.name), currency)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-muted">
        "Leads (Meta)" is Meta's own count. "Per lead in Sales" uses the leads that reached Sales under the lead source name above, so the
        two can differ. Amounts are in the ad account's currency.
      </p>
    </div>
  );
}
