"use client";

import { EngineQueue } from "@/features/approvals/EngineQueue";
import {
  type ApprovalsPayload,
  type LedgerRow,
  type PendingAction,
  agentLabel,
  approvalLabel,
  changedFields,
  daysLeft,
  editableFields,
  levelLabel,
  ruleLabel,
  stateLabel,
  stateTone,
} from "@/features/approvals/view";
import { api } from "@/lib/api";
import { Check, Clock, Pencil, ShieldCheck, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

const TONE = {
  good: "bg-emerald-500/15 text-emerald-700",
  bad: "bg-red-500/15 text-red-700",
  wait: "bg-amber-500/15 text-amber-700",
  quiet: "bg-ink/10 text-muted",
} as const;

function when(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

type Answer = (id: string, verb: "confirm" | "cancel" | "defer", edits?: Record<string, string>) => void;
type Always = (item: PendingAction) => void;

function PendingCard({ item, onAnswer, onAlways }: { item: PendingAction; onAnswer: Answer; onAlways: Always }) {
  const left = daysLeft(item.expires_at);
  const original = editableFields(item.fields);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(original);
  return (
    <li className="glass-tile rounded-2xl p-4">
      <p className="text-sm font-medium text-ink">{item.summary}</p>
      {editing ? (
        <div className="mt-2 space-y-2">
          {Object.keys(original).map((key) => (
            <label key={key} className="block text-xs capitalize text-muted">
              {key.replace(/_/g, " ")}
              <input
                className="mt-1 min-h-9 w-full rounded-lg border border-line px-2 py-1 text-sm normal-case text-ink"
                value={draft[key] ?? ""}
                onChange={(event) => setDraft({ ...draft, [key]: event.target.value })}
              />
            </label>
          ))}
        </div>
      ) : (
        <dl className="mt-2 grid gap-x-4 gap-y-1 text-xs text-muted sm:grid-cols-2">
          {Object.entries(item.details).map(([key, value]) => (
            <div key={key} className="flex gap-2">
              <dt className="capitalize">{key}:</dt>
              <dd className="min-w-0 break-words text-ink">{value}</dd>
            </div>
          ))}
        </dl>
      )}
      {left !== null ? (
        <p className="mt-2 text-xs text-muted">
          Waits {left} more {left === 1 ? "day" : "days"}, then expires.
        </p>
      ) : null}
      {item.can_answer === false ? (
        <p className="mt-3 text-xs text-muted">Someone with the right role needs to answer this one.</p>
      ) : (
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onAnswer(item.id, "confirm", editing ? changedFields(original, draft) : undefined)}
            className="inline-flex h-9 items-center gap-1.5 rounded-full bg-accent-strong px-4 text-xs text-white"
          >
            <Check size={14} aria-hidden /> {editing ? "Approve with changes" : "Approve"}
          </button>
          <button
            type="button"
            onClick={() => setEditing(!editing)}
            className="inline-flex h-9 items-center gap-1.5 rounded-full border border-ink/20 px-4 text-xs text-ink hover:bg-ink/10"
          >
            <Pencil size={14} aria-hidden /> {editing ? "Stop editing" : "Edit"}
          </button>
          <button
            type="button"
            onClick={() => onAnswer(item.id, "defer")}
            className="inline-flex h-9 items-center gap-1.5 rounded-full border border-ink/20 px-4 text-xs text-ink hover:bg-ink/10"
          >
            <Clock size={14} aria-hidden /> Later
          </button>
          <button
            type="button"
            onClick={() => onAnswer(item.id, "cancel")}
            className="inline-flex h-9 items-center gap-1.5 rounded-full border border-ink/20 px-4 text-xs text-ink hover:bg-ink/10"
          >
            <X size={14} aria-hidden /> Reject
          </button>
          <button
            type="button"
            onClick={() => onAlways(item)}
            className="inline-flex h-9 items-center gap-1.5 rounded-full border border-ink/20 px-4 text-xs text-ink hover:bg-ink/10"
          >
            <ShieldCheck size={14} aria-hidden /> Always allow this
          </button>
        </div>
      )}
    </li>
  );
}

function Row({ row }: { row: LedgerRow }) {
  return (
    <li className="glass-tile flex flex-wrap items-center gap-x-3 gap-y-1 rounded-2xl px-4 py-2.5">
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm text-ink">{row.summary || row.tool}</span>
        <span className="block text-xs text-muted">
          {agentLabel(row.agent_key)} · {levelLabel(row.level)} · {approvalLabel(row.approval)} · {when(row.created_at)}
        </span>
        {row.error ? <span className="block text-xs text-red-700">{row.error}</span> : null}
      </span>
      <span className={`rounded-full px-2.5 py-1 text-xs ${TONE[stateTone(row.state)]}`}>{stateLabel(row.state)}</span>
    </li>
  );
}

export default function ApprovalsPage() {
  const [data, setData] = useState<ApprovalsPayload | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(() => {
    api<ApprovalsPayload>("/v1/assistant/approvals")
      .then((payload) => {
        setData(payload);
        setFailed(false);
      })
      .catch(() => setFailed(true));
  }, []);

  useEffect(load, [load]);

  async function answer(id: string, verb: "confirm" | "cancel" | "defer", edits?: Record<string, string>) {
    const body = verb === "confirm" && edits && Object.keys(edits).length > 0 ? JSON.stringify({ edits }) : undefined;
    await api(`/v1/assistant/actions/${id}/${verb}`, { method: "POST", body }).catch(() => undefined);
    load();
  }

  async function always(item: PendingAction) {
    await api("/v1/assistant/approval-rules", { method: "POST", body: JSON.stringify({ kind: item.kind, action_id: item.id }) }).catch(
      () => undefined,
    );
    load();
  }

  async function stop(kind: string) {
    await api(`/v1/assistant/approval-rules/${kind}`, { method: "DELETE" }).catch(() => undefined);
    load();
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <header>
        <h1 className="display flex items-center gap-2 text-3xl leading-tight">
          <ShieldCheck size={26} aria-hidden /> Approvals
        </h1>
        <p className="mt-1 text-sm text-muted">What your agents want to do, and everything they have done. You stay in charge.</p>
      </header>
      {failed ? <p className="text-sm text-red-700">Could not load this right now.</p> : null}
      <EngineQueue />
      <section aria-label="Waiting for you" className="space-y-2">
        <h2 className="text-sm font-semibold">Waiting for you</h2>
        {data && data.pending.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-line px-4 py-5 text-center text-sm text-muted">
            Nothing is waiting. Your agents will ask here when they need you.
          </p>
        ) : (
          <ul className="space-y-2">
            {data?.pending.map((item) => (
              <PendingCard key={item.id} item={item} onAnswer={answer} onAlways={always} />
            ))}
          </ul>
        )}
      </section>
      {data?.rules && data.rules.length > 0 ? (
        <section aria-label="Always allowed" className="space-y-2">
          <h2 className="text-sm font-semibold">Always allowed</h2>
          <ul className="space-y-2">
            {data.rules.map((rule) => (
              <li key={rule.kind} className="glass-tile flex items-center justify-between gap-3 rounded-2xl px-4 py-2.5">
                <span className="text-sm text-ink">{ruleLabel(rule)}</span>
                <button
                  type="button"
                  onClick={() => stop(rule.kind)}
                  className="inline-flex h-9 items-center rounded-full border border-ink/20 px-4 text-xs text-ink hover:bg-ink/10"
                >
                  Stop allowing
                </button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      <section aria-label="Activity" className="space-y-2">
        <h2 className="text-sm font-semibold">Activity</h2>
        {data && data.recent.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-line px-4 py-5 text-center text-sm text-muted">No agent activity yet.</p>
        ) : (
          <ul className="space-y-2">
            {data?.recent.map((row) => (
              <Row key={row.id} row={row} />
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
