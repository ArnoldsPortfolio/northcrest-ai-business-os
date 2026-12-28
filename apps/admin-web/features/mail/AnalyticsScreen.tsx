"use client";

import { ErrorState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useEffect, useState } from "react";
import {
  type Analytics,
  type Drill,
  PRIORITY_LABEL,
  type Preset,
  type Thread,
  drillPath,
  formatMinutes,
  presetRange,
  priorityTone,
} from "./mail";

type Load<T> = { status: "loading" } | { status: "error" } | { status: "ready"; data: T };

/** How fast the team answers. Every number says what it counts and opens the conversations behind it. */
export function AnalyticsScreen({ onOpen }: { onOpen: (threadId: string) => void }) {
  const [preset, setPreset] = useState<Preset>("30");
  const [range, setRange] = useState(() => presetRange(30));
  const [report, setReport] = useState<Load<Analytics>>({ status: "loading" });
  const [drill, setDrill] = useState<Drill | null>(null);
  const [behind, setBehind] = useState<Load<Thread[]>>({ status: "loading" });
  const [problem, setProblem] = useState("");
  const [nonce, setNonce] = useState(0);

  // biome-ignore lint/correctness/useExhaustiveDependencies: nonce is the retry trigger
  useEffect(() => {
    setReport({ status: "loading" });
    setProblem("");
    api<Analytics>(`/v1/mail/analytics?since=${range.since}&until=${range.until}`)
      .then((data) => setReport({ status: "ready", data }))
      .catch((reason: Error) => {
        setReport({ status: "error" });
        setProblem(reason.message.includes("range") || reason.message.includes("date") ? "That date range is not valid." : "");
      });
  }, [range.since, range.until, nonce]);

  useEffect(() => {
    if (!drill) return;
    setBehind({ status: "loading" });
    api<{ threads: Thread[] }>(drillPath(drill, range.since, range.until))
      .then((body) => setBehind({ status: "ready", data: body.threads }))
      .catch(() => setBehind({ status: "error" }));
  }, [drill, range.since, range.until]);

  function pick(next: Preset) {
    setPreset(next);
    if (next !== "custom") setRange(presetRange(Number(next)));
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Date range">
        <select
          aria-label="Range"
          className="rounded-xl border border-line bg-transparent px-2 py-1.5 text-sm"
          value={preset}
          onChange={(event) => pick(event.target.value as Preset)}
        >
          <option value="7">Last 7 days</option>
          <option value="30">Last 30 days</option>
          <option value="90">Last 90 days</option>
          <option value="custom">Custom range</option>
        </select>
        <input
          type="date"
          aria-label="From"
          className="rounded-xl border border-line bg-transparent px-2 py-1 text-sm"
          value={range.since}
          max={range.until}
          onChange={(event) => {
            setPreset("custom");
            if (event.target.value) setRange({ ...range, since: event.target.value });
          }}
        />
        <input
          type="date"
          aria-label="To"
          className="rounded-xl border border-line bg-transparent px-2 py-1 text-sm"
          value={range.until}
          min={range.since}
          onChange={(event) => {
            setPreset("custom");
            if (event.target.value) setRange({ ...range, until: event.target.value });
          }}
        />
      </div>

      {report.status === "loading" ? <p className="text-sm text-muted">Loading analytics…</p> : null}
      {report.status === "error" ? (
        problem ? (
          <p role="alert" className="text-sm">
            {problem}
          </p>
        ) : (
          <ErrorState what="Analytics" onRetry={() => setNonce(nonce + 1)} />
        )
      ) : null}
      {report.status === "ready" ? <Tiles data={report.data} drill={drill} onDrill={setDrill} /> : null}

      {drill ? (
        <section aria-label="Conversations behind this number" className="glass-tile rounded-2xl p-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-medium">Behind the number: {drill.label}</h2>
            <Button size="sm" variant="ghost" onClick={() => setDrill(null)}>
              Close
            </Button>
          </div>
          {behind.status === "loading" ? <p className="text-sm text-muted">Loading conversations…</p> : null}
          {behind.status === "error" ? <p className="text-sm">These conversations could not load.</p> : null}
          {behind.status === "ready" && behind.data.length === 0 ? <p className="text-sm">No conversations for this number.</p> : null}
          {behind.status === "ready" ? (
            <ul className="mt-2 space-y-1.5">
              {behind.data.map((thread) => (
                <li key={thread.id}>
                  <button
                    type="button"
                    onClick={() => onOpen(thread.id)}
                    className="flex w-full flex-wrap items-center gap-2 rounded-xl border border-line p-2 text-left text-sm hover:bg-ink/5"
                  >
                    <span className="font-medium">{thread.contact_name || thread.contact_email}</span>
                    <span className="min-w-0 flex-1 truncate">{thread.subject}</span>
                    {thread.response_minutes !== undefined ? (
                      <Badge tone="info">Replied in {formatMinutes(thread.response_minutes)}</Badge>
                    ) : null}
                    <Badge tone={priorityTone(thread.priority)}>{PRIORITY_LABEL[thread.priority]}</Badge>
                    <Badge>{thread.owner_name ?? "Unassigned"}</Badge>
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}

function Tiles({ data, drill, onDrill }: { data: Analytics; drill: Drill | null; onDrill: (drill: Drill) => void }) {
  const tile = "glass-tile rounded-2xl p-3 space-y-1";
  const active = (metric: Drill["metric"]) => drill?.metric === metric;
  const fr = data.first_response;
  const peak = Math.max(1, ...data.volume.by_day.map((day) => day.count));
  return (
    <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
      <section className={cn(tile, active("first_response") ? "ring-2 ring-accent" : "")} aria-label="First response time">
        <h2 className="text-xs">First response time</h2>
        <p className="text-2xl font-semibold">
          {formatMinutes(fr.average_minutes)} <span className="text-sm font-normal">average</span>
        </p>
        <p className="text-sm">
          {formatMinutes(fr.median_minutes)} median · {fr.answered} answered
        </p>
        <Definition text={fr.definition} />
        <Button
          size="sm"
          variant="outline"
          disabled={fr.answered === 0}
          onClick={() => onDrill({ metric: "first_response", label: "First response time, slowest first" })}
        >
          See conversations
        </Button>
      </section>

      <section className={cn(tile, active("unanswered") ? "ring-2 ring-accent" : "")} aria-label="Unanswered conversations">
        <h2 className="text-xs">Unanswered conversations</h2>
        <p className="text-2xl font-semibold">{data.unanswered.count}</p>
        <Definition text={data.unanswered.definition} />
        <Button
          size="sm"
          variant="outline"
          disabled={data.unanswered.count === 0}
          onClick={() => onDrill({ metric: "unanswered", label: "Unanswered conversations" })}
        >
          See conversations
        </Button>
      </section>

      <section className={cn(tile, active("overdue") ? "ring-2 ring-accent" : "")} aria-label="Overdue follow-ups">
        <h2 className="text-xs">Overdue follow-ups</h2>
        <p className="text-2xl font-semibold">{data.overdue.count}</p>
        <Definition text={data.overdue.definition} />
        <Button
          size="sm"
          variant="outline"
          disabled={data.overdue.count === 0}
          onClick={() => onDrill({ metric: "overdue", label: "Overdue follow-ups" })}
        >
          See conversations
        </Button>
      </section>

      <section className={cn(tile, "md:col-span-1", active("open") ? "ring-2 ring-accent" : "")} aria-label="Open conversations by owner">
        <h2 className="text-xs">Open conversations by owner</h2>
        {data.open_by_owner.rows.length === 0 ? <p className="text-sm">Nothing is open.</p> : null}
        <ul className="space-y-1">
          {data.open_by_owner.rows.map((row) => (
            <li key={row.owner_id ?? "none"}>
              <button
                type="button"
                className="flex w-full items-center justify-between rounded-lg px-2 py-1 text-sm hover:bg-ink/5"
                onClick={() =>
                  onDrill({ metric: "open", owner: row.owner_id ?? "unassigned", label: `Open conversations: ${row.owner_name}` })
                }
              >
                <span>{row.owner_name}</span>
                <span className="font-semibold">{row.count}</span>
              </button>
            </li>
          ))}
        </ul>
        <Definition text={data.open_by_owner.definition} />
      </section>

      <section
        className={cn(tile, "md:col-span-1 xl:col-span-2", active("volume") ? "ring-2 ring-accent" : "")}
        aria-label="Incoming conversations over time"
      >
        <h2 className="text-xs">Incoming conversations over time</h2>
        <p className="text-2xl font-semibold">
          {data.volume.total}{" "}
          <span className="text-sm font-normal">
            new in {data.range.days} day{data.range.days === 1 ? "" : "s"}
          </span>
        </p>
        <ul className="flex h-24 items-end gap-0.5" aria-label="Conversations per day">
          {data.volume.by_day.map((day) => (
            <li key={day.day} className="flex h-full min-w-0 flex-1 items-end">
              <button
                type="button"
                title={`${day.day}: ${day.count}`}
                aria-label={`${day.day}: ${day.count} new`}
                disabled={day.count === 0}
                onClick={() => onDrill({ metric: "volume", day: day.day, label: `New on ${day.day}` })}
                className="w-full rounded-t bg-accent/70 hover:bg-accent-strong disabled:bg-ink/10"
                style={{ height: `${Math.max(4, (day.count / peak) * 100)}%` }}
              />
            </li>
          ))}
        </ul>
        <Definition text={data.volume.definition} />
        <Button
          size="sm"
          variant="outline"
          disabled={data.volume.total === 0}
          onClick={() => onDrill({ metric: "volume", label: "All new conversations in the range" })}
        >
          See conversations
        </Button>
      </section>
    </div>
  );
}

function Definition({ text }: { text: string }) {
  return <p className="text-xs text-muted">What this counts: {text}</p>;
}
