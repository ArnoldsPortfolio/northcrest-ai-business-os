"use client";

import { api } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import { useState } from "react";
import { type HomeOverview, agoLabel, barWidth, goalLine, moneyText, parseGoal, sourceLabel, whenLabel } from "./overview";

export function HomeCards({ owner, enabled = true }: { owner: boolean; enabled?: boolean }) {
  const overview = useResource<HomeOverview | null>(
    () => (enabled ? api<HomeOverview>("/v1/home/overview") : Promise.resolve(null)),
    `home-overview-${owner}-${enabled}`,
    20_000,
  );
  if (overview.status !== "ready" || !overview.data) return null;
  const now = new Date();
  const { month, upcoming, lead_feed: feed } = overview.data;
  return (
    <div className="grid gap-3 md:grid-cols-2" data-home-cards>
      {owner ? <RevenueCard month={month} onSaved={overview.reload} /> : null}
      <section aria-label="Coming up" className="glass-tile rounded-3xl p-4">
        <h2 className="text-sm font-bold text-ink">Coming up</h2>
        {upcoming.length === 0 ? <p className="mt-2 text-sm text-muted">Nothing on the calendar this week.</p> : null}
        <ul className="mt-2 space-y-1.5">
          {upcoming.slice(0, 5).map((item) => (
            <li key={`${item.kind}-${item.starts_at}-${item.title}`} className="flex items-baseline justify-between gap-3 text-sm">
              <span className="min-w-0 truncate font-medium text-ink">{item.title}</span>
              <span className="shrink-0 text-xs text-muted">{whenLabel(item.starts_at, now)}</span>
            </li>
          ))}
        </ul>
      </section>
      <section aria-label="New leads" className="glass-tile rounded-3xl p-4 md:col-span-2">
        <h2 className="text-sm font-bold text-ink">New leads</h2>
        {feed.length === 0 ? <p className="mt-2 text-sm text-muted">No leads yet. They show up here with where they came from.</p> : null}
        <ul className="mt-2 space-y-1.5">
          {feed.slice(0, 5).map((lead) => (
            <li key={lead.id} className="flex items-center justify-between gap-3 text-sm">
              <span className="min-w-0 truncate text-ink">
                <span className="mr-2 rounded-full border border-ink/25 px-2 py-0.5 text-[11px] font-bold uppercase tracking-wide">
                  {sourceLabel(lead.source)}
                </span>
                {lead.name || "New lead"}
              </span>
              <span className="shrink-0 text-xs text-muted">{agoLabel(lead.created_at, now)}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function RevenueCard({ month, onSaved }: { month: HomeOverview["month"]; onSaved: () => void }) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  async function save() {
    const amount = parseGoal(text);
    if (amount === null) {
      setError("Type a dollar amount, like 50000.");
      return;
    }
    try {
      await api("/v1/home/revenue-goal", { method: "PUT", body: JSON.stringify({ amount }) });
      setEditing(false);
      setError("");
      onSaved();
    } catch {
      setError("That did not save. Try again.");
    }
  }
  return (
    <section aria-label="Revenue this month" className="glass-tile rounded-3xl p-4">
      <h2 className="text-sm font-bold text-ink">Revenue this month</h2>
      <p className="mt-1 text-2xl font-bold text-ink">{moneyText(month.revenue)}</p>
      <p className="text-xs text-muted">
        {month.sales ?? 0} sales · {month.new_leads ?? 0} new leads
      </p>
      <div aria-hidden className="mt-3 h-2 overflow-hidden rounded-full bg-ink/15">
        <div className="h-full rounded-full bg-accent-strong" style={{ width: `${barWidth(month.percent_of_goal)}%` }} />
      </div>
      <div className="mt-2 flex items-center justify-between gap-2">
        <p className="text-xs font-medium text-ink">{goalLine(month)}</p>
        {editing ? null : (
          <button type="button" onClick={() => setEditing(true)} className="text-xs underline">
            {month.goal ? "Change goal" : "Set goal"}
          </button>
        )}
      </div>
      {editing ? (
        <div className="mt-2 flex gap-2">
          <label className="sr-only" htmlFor="revenue-goal">
            Monthly revenue goal
          </label>
          <input
            id="revenue-goal"
            inputMode="decimal"
            value={text}
            onChange={(event) => setText(event.target.value)}
            placeholder="50000"
            className="min-w-0 flex-1 rounded-xl border border-ink/25 bg-transparent px-3 py-1.5 text-sm text-ink"
          />
          <button
            type="button"
            onClick={() => void save()}
            className="rounded-xl bg-accent-strong px-3 py-1.5 text-sm font-medium text-white"
          >
            Save
          </button>
        </div>
      ) : null}
      {error ? <p className="mt-1 text-xs text-muted">{error}</p> : null}
    </section>
  );
}
