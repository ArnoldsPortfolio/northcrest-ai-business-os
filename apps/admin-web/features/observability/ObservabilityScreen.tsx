"use client";

import { api } from "@/lib/api";
import { useCallback, useEffect, useState } from "react";
import { FunnelSection } from "./FunnelSection";
import { HealthSection } from "./HealthSection";
import { LogsSection } from "./LogsSection";
import { SmsSection } from "./SmsSection";
import { REFRESH_MS, formatLocalTime, observabilityPath, shouldAutoRefresh } from "./refresh";
import type { ObservabilityPayload } from "./types";

/** Platform admin: deploy health, signup funnel, SMS, and structured logs. */
export function ObservabilityScreen() {
  const [data, setData] = useState<ObservabilityPayload | null>(null);
  const [error, setError] = useState("");
  const [level, setLevel] = useState("");
  const [category, setCategory] = useState("");
  const [updated, setUpdated] = useState<Date | null>(null);

  const load = useCallback(() => {
    api<ObservabilityPayload>(observabilityPath(level, category))
      .then((payload) => {
        setData(payload);
        setError("");
        setUpdated(new Date());
      })
      .catch(() => setError("Observability is for the platform admin."));
  }, [level, category]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    const tick = () => {
      if (shouldAutoRefresh(document.visibilityState)) load();
    };
    const timer = window.setInterval(tick, REFRESH_MS);
    const onVisible = () => {
      if (document.visibilityState === "visible") load();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [load]);

  return (
    <div className="max-w-4xl space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="display text-4xl">Observability</h1>
          <p className="text-sm text-muted">
            Health, signups, texts, and logs for the platform admin. This page refreshes every 30 seconds while the tab is open.
          </p>
        </div>
        <div className="flex items-center gap-3">
          {updated ? <p className="text-sm text-muted">Updated {formatLocalTime(updated)}</p> : null}
          <button
            type="button"
            onClick={() => load()}
            className="min-h-10 rounded-full bg-accent-strong px-4 text-sm font-medium text-white"
          >
            Refresh now
          </button>
        </div>
      </div>
      {error ? <p className="text-sm text-muted">{error}</p> : null}
      {data ? (
        <>
          <HealthSection health={data.health} />
          <FunnelSection funnel={data.funnel} />
          <SmsSection sms={data.sms} />
          <LogsSection
            count24h={data.errors.count_24h}
            count7d={data.errors.count_7d}
            recent={data.errors.recent}
            runs={data.errors.runs}
            retentionDays={data.retention_days}
            level={level}
            category={category}
            onLevel={setLevel}
            onCategory={setCategory}
          />
        </>
      ) : null}
    </div>
  );
}
