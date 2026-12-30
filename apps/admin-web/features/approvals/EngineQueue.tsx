"use client";

import { api } from "@/lib/api";
import { Check, ListChecks, Workflow, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import {
  type EngineApproval,
  type EngineRun,
  type EngineTask,
  approvalDetails,
  approverLabel,
  gateLabel,
  hoursLeft,
  runState,
  workflowLabel,
} from "./engine";

const TONE = {
  good: "bg-emerald-500/15 text-emerald-700",
  bad: "bg-red-500/15 text-red-700",
  wait: "bg-amber-500/15 text-amber-700",
  quiet: "bg-ink/10 text-muted",
} as const;

const BUTTON = "inline-flex h-9 items-center gap-1.5 rounded-full border border-ink/20 px-4 text-xs text-ink hover:bg-ink/10";

function ApprovalCard({ item, onAnswer }: { item: EngineApproval; onAnswer: (item: EngineApproval, approved: boolean) => void }) {
  const left = hoursLeft(item.expires_at);
  return (
    <li className="glass-tile rounded-2xl p-4">
      <p className="text-sm font-medium text-ink">{gateLabel(item.step_key)}</p>
      <p className="text-xs text-muted">{workflowLabel(item.workflow_key)}</p>
      <dl className="mt-2 grid gap-x-4 gap-y-1 text-xs text-muted sm:grid-cols-2">
        {approvalDetails(item.payload).map(([label, value]) => (
          <div key={label} className="flex gap-2">
            <dt>{label}:</dt>
            <dd className="min-w-0 break-words text-ink">{value}</dd>
          </div>
        ))}
      </dl>
      {left !== null ? (
        <p className="mt-2 text-xs text-muted">Expires in about {left} hours. If nobody answers, it counts as a no.</p>
      ) : null}
      {item.can_answer ? (
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onAnswer(item, true)}
            className="inline-flex h-9 items-center gap-1.5 rounded-full bg-accent-strong px-4 text-xs text-white"
          >
            <Check size={14} aria-hidden /> Approve
          </button>
          <button type="button" onClick={() => onAnswer(item, false)} className={BUTTON}>
            <X size={14} aria-hidden /> Reject
          </button>
        </div>
      ) : (
        <p className="mt-3 text-xs text-muted">Only {approverLabel(item.approvers)} can answer this one.</p>
      )}
    </li>
  );
}

export function EngineQueue() {
  const [approvals, setApprovals] = useState<EngineApproval[] | null>(null);
  const [tasks, setTasks] = useState<EngineTask[]>([]);
  const [runs, setRuns] = useState<EngineRun[]>([]);
  const [failed, setFailed] = useState(false);
  const [note, setNote] = useState("");

  const load = useCallback(() => {
    Promise.all([
      api<{ items: EngineApproval[] }>("/v1/engine/approvals"),
      api<{ items: EngineTask[] }>("/v1/engine/tasks"),
      api<{ items: EngineRun[] }>("/v1/engine/runs?limit=10"),
    ])
      .then(([a, t, r]) => {
        setApprovals(a.items);
        setTasks(t.items);
        setRuns(r.items);
        setFailed(false);
      })
      .catch(() => setFailed(true));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function answer(item: EngineApproval, approved: boolean) {
    setNote("");
    await api(`/v1/engine/approvals/${item.id}/decide`, {
      method: "POST",
      body: JSON.stringify({ approved, seen_hash: item.payload_hash }),
    }).catch(() => setNote("That answer was not accepted. It may have changed or expired. Reload and look again."));
    load();
  }

  async function finish(task: EngineTask) {
    setNote("");
    await api(`/v1/engine/runs/${task.run_id}/tasks/${task.step_key}/complete`, { method: "POST" }).catch(() =>
      setNote("That task could not be marked done."),
    );
    load();
  }

  if (failed) return null; // the engine pages are for office roles; anyone else just sees the agent approvals
  return (
    <section aria-label="Workflows" className="space-y-4">
      <h2 className="flex items-center gap-2 text-sm font-semibold">
        <Workflow size={16} aria-hidden /> Workflows
      </h2>
      {note ? <p className="text-sm text-red-700">{note}</p> : null}
      <div className="space-y-2">
        <h3 className="text-xs font-semibold text-muted">Waiting for approval</h3>
        {approvals && approvals.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-line px-4 py-4 text-center text-sm text-muted">
            No workflow is waiting on an approval.
          </p>
        ) : (
          <ul className="space-y-2">
            {approvals?.map((item) => (
              <ApprovalCard key={item.id} item={item} onAnswer={answer} />
            ))}
          </ul>
        )}
      </div>
      <div className="space-y-2">
        <h3 className="flex items-center gap-1.5 text-xs font-semibold text-muted">
          <ListChecks size={14} aria-hidden /> Tasks handed to people
        </h3>
        {tasks.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-line px-4 py-4 text-center text-sm text-muted">No open tasks.</p>
        ) : (
          <ul className="space-y-2">
            {tasks.map((task) => (
              <li key={task.id} className="glass-tile flex flex-wrap items-center gap-3 rounded-2xl px-4 py-3">
                <span className="min-w-0 flex-1">
                  <span className="block text-sm text-ink">{task.title}</span>
                  <span className="block text-xs text-muted">For the {task.assigned_role}</span>
                </span>
                <button type="button" onClick={() => finish(task)} className={BUTTON}>
                  <Check size={14} aria-hidden /> Mark done
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
      {runs.length > 0 ? (
        <div className="space-y-2">
          <h3 className="text-xs font-semibold text-muted">Recent runs</h3>
          <ul className="space-y-2">
            {runs.map((run) => {
              const state = runState(run.status);
              return (
                <li key={run.id} className="glass-tile flex flex-wrap items-center gap-x-3 gap-y-1 rounded-2xl px-4 py-2.5">
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm text-ink">
                      {workflowLabel(run.workflow_key)}
                      {run.customer ? ` · ${run.customer}` : ""}
                      {run.dry_run ? " · practice run" : ""}
                    </span>
                    {run.error ? <span className="block text-xs text-red-700">{run.error}</span> : null}
                  </span>
                  <span className={`rounded-full px-2.5 py-1 text-xs ${TONE[state.tone]}`}>{state.label}</span>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
