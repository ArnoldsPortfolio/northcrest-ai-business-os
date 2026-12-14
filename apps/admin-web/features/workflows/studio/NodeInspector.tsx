"use client";

import type { RunSnapshot } from "./status";

export function NodeInspector({
  stepId,
  title,
  kind,
  owner,
  inputs,
  outputs,
  runs,
  onOpenDiagram,
}: {
  stepId: string;
  title: string;
  kind: string;
  owner: string;
  inputs: string[];
  outputs: string[];
  runs: RunSnapshot[];
  onOpenDiagram: () => void;
}) {
  const recent = runs.filter((run) => (run.output?.trace ?? []).includes(stepId)).slice(0, 5);
  const errorCount = runs
    .filter((run) => run.status === "failed" || run.status === "dead_letter")
    .filter((run) => (run.output?.trace ?? []).includes(stepId)).length;
  return (
    <section className="rounded-3xl border border-line bg-[var(--card)] p-3">
      <h2 className="mb-2 text-xs font-semibold uppercase tracking-[0.16em] text-muted">Node</h2>
      <p className="text-sm font-medium">{title}</p>
      <p className="mt-1 text-xs text-muted">
        {kind} · {stepId}
      </p>
      <dl className="mt-3 space-y-2 text-xs">
        <div>
          <dt className="uppercase tracking-wide text-muted">Owner</dt>
          <dd>{owner}</dd>
        </div>
        <div>
          <dt className="uppercase tracking-wide text-muted">Inputs</dt>
          <dd>{inputs.length ? inputs.join(", ") : "Start of the flow"}</dd>
        </div>
        <div>
          <dt className="uppercase tracking-wide text-muted">Outputs</dt>
          <dd>{outputs.length ? outputs.join(", ") : "End of the flow"}</dd>
        </div>
        <div>
          <dt className="uppercase tracking-wide text-muted">Errors</dt>
          <dd>{errorCount}</dd>
        </div>
      </dl>
      <h3 className="mt-3 text-[10px] uppercase tracking-wide text-muted">Recent runs</h3>
      {recent.length === 0 ? <p className="text-xs text-muted">No run has passed this step yet.</p> : null}
      <ul className="mt-1 space-y-1">
        {recent.map((run, index) => (
          <li key={`${run.status}-${index}`} className="text-xs uppercase tracking-wide">
            {run.status}
          </li>
        ))}
      </ul>
      <a href="#run-history" className="mt-3 inline-block text-xs underline">
        Open logs
      </a>
      <button type="button" onClick={onOpenDiagram} className="mt-3 block rounded-full border border-line px-3 py-1 text-xs">
        Open diagram
      </button>
    </section>
  );
}
