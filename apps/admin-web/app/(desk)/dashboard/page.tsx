"use client";

import { api } from "@/lib/api";
import { useEffect, useState } from "react";

type Metric = {
  agent_key: string;
  display_name: string;
  sector: string;
  status: string;
  tasks_run: number;
  success_rate: string;
  error_rate: string;
  latency_ms: number;
  cost_amount: string;
  tokens: number;
  handoffs: number;
  escalations: number;
  last_activity: string;
};

type Activity = {
  sector: string;
  actor_kind: string;
  actor_name: string;
  summary: string;
  status: string;
  created_at: string;
};

type Dashboard = {
  counts: { leads: number; open_jobs: number; quotes_waiting: number; open_escalations: number };
  metrics: Metric[];
  activity: Activity[];
};

const sectors = ["Marketing", "Sales", "Operations", "Finance", "Customer Service"];

export default function DashboardPage() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Dashboard>("/v1/dashboard")
      .then(setData)
      .catch(() => setError("The desk could not load."));
  }, []);

  if (error) return <p>{error}</p>;
  if (!data) return <div className="h-40 animate-pulse rounded-3xl bg-black/5" />;

  return (
    <div className="space-y-8">
      <header>
        <h1 className="display text-4xl">Today</h1>
        <p className="text-sm opacity-70">Seeded operations for Summit Peak. Vendor spend is zero.</p>
      </header>
      <section className="grid gap-3 sm:grid-cols-4">
        <Stat label="Open leads" value={data.counts.leads} />
        <Stat label="Jobs in motion" value={data.counts.open_jobs} />
        <Stat label="Quotes waiting" value={data.counts.quotes_waiting} />
        <Stat label="Escalations" value={data.counts.open_escalations} />
      </section>
      <section>
        <h2 className="display mb-3 text-2xl">Agent metrics</h2>
        <div className="grid gap-3 lg:grid-cols-2">
          {data.metrics.map((metric) => (
            <article key={metric.agent_key} className="rounded-3xl border border-line bg-[var(--card)] p-4">
              <div className="flex items-center justify-between">
                <h3 className="font-medium">{metric.display_name}</h3>
                <span className="rounded-full bg-black/5 px-2 py-1 text-xs">{metric.status}</span>
              </div>
              <p className="text-xs opacity-60">{metric.sector}</p>
              <dl className="mt-3 grid grid-cols-4 gap-2 text-sm">
                <Cell label="Tasks" value={metric.tasks_run} />
                <Cell label="Success" value={`${metric.success_rate}%`} />
                <Cell label="Errors" value={`${metric.error_rate}%`} />
                <Cell label="Latency" value={`${metric.latency_ms} ms`} />
                <Cell label="Cost" value={`$${metric.cost_amount}`} />
                <Cell label="Tokens" value={metric.tokens} />
                <Cell label="Handoffs" value={metric.handoffs} />
                <Cell label="Escalations" value={metric.escalations} />
              </dl>
            </article>
          ))}
        </div>
      </section>
      <section>
        <h2 className="display mb-3 text-2xl">Fleet activity</h2>
        <div className="grid gap-3 lg:grid-cols-5">
          {sectors.map((sector) => {
            const items = data.activity.filter((row) => row.sector === sector);
            const attention = items.some((row) => row.status !== "ok");
            return (
              <article key={sector} className="rounded-3xl border border-line bg-[var(--card)] p-3">
                <h3 className="text-sm font-medium">{sector}</h3>
                <p className="mb-2 text-xs text-pine">{attention ? "Needs a look" : "Quiet"}</p>
                <ul className="space-y-2 text-xs">
                  {items.slice(0, 4).map((row) => (
                    <li key={`${row.actor_name}-${row.summary}`}>
                      <span className="opacity-60">{row.actor_kind === "engineer" ? row.actor_name : row.actor_name}</span>
                      <span className="mt-1 block">{row.summary}</span>
                    </li>
                  ))}
                  {items.length === 0 ? <li className="opacity-60">No updates yet.</li> : null}
                </ul>
              </article>
            );
          })}
        </div>
      </section>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <article className="rounded-3xl border border-line bg-[var(--card)] p-4">
      <p className="text-xs uppercase tracking-wide opacity-60">{label}</p>
      <p className="display text-4xl">{value}</p>
    </article>
  );
}

function Cell({ label, value }: { label: string; value: string | number }) {
  return (
    <div>
      <dt className="text-xs opacity-50">{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}
