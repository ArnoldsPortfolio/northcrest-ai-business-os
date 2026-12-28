"use client";

import { api } from "@/lib/api";
import { useEffect, useState } from "react";

type Setting = { step_id: string; email: string; timeframe: string; delay_seconds: number | null; notes: string };

type DiagramStep = {
  id: string;
  kind: string;
  title: string;
  x: number;
  y: number;
  w: number;
  h: number;
  setting: Setting;
};

type Diagram = { node_key: string; name: string; image: string; steps: DiagramStep[] };

export function DiagramView({
  workflowId,
  nodeKey,
  initialStep,
  onClose,
}: {
  workflowId: string;
  nodeKey: string;
  initialStep?: string | null;
  onClose: () => void;
}) {
  const [diagram, setDiagram] = useState<Diagram | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [draft, setDraft] = useState<Setting | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let cancelled = false;
    api<Diagram>(`/v1/workflows/${workflowId}/diagrams/${nodeKey}`)
      .then((loaded) => {
        if (cancelled) return;
        setDiagram(loaded);
        const first = loaded.steps.find((step) => step.id === initialStep) ?? loaded.steps[0];
        if (first) {
          setSelected(first.id);
          setDraft(first.setting);
        }
      })
      .catch((reason: Error) => setError(reason.message));
    return () => {
      cancelled = true;
    };
  }, [initialStep, nodeKey, workflowId]);

  function choose(step: DiagramStep) {
    setSelected(step.id);
    setDraft(step.setting);
    setNotice("");
    setError("");
  }

  async function save() {
    if (!draft || !selected) return;
    setError("");
    try {
      const saved = await api<Setting>(`/v1/workflows/${workflowId}/diagrams/${nodeKey}/steps/${selected}`, {
        method: "PUT",
        body: JSON.stringify({
          email: draft.email,
          timeframe: draft.timeframe,
          delay_seconds: draft.delay_seconds,
          notes: draft.notes,
        }),
      });
      const loaded = await api<Diagram>(`/v1/workflows/${workflowId}/diagrams/${nodeKey}`);
      setDiagram(loaded);
      const step = loaded.steps.find((item) => item.id === selected);
      setDraft(step?.setting ?? saved);
      setNotice("Saved.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save this step");
    }
  }

  const active = diagram?.steps.find((step) => step.id === selected) ?? null;

  return (
    <dialog
      open
      aria-labelledby="diagram-title"
      style={{ position: "fixed" }}
      className="inset-0 z-[70] m-0 h-screen max-h-none w-screen max-w-none bg-ink/50 p-4"
    >
      <div className="mx-auto flex h-full max-w-6xl flex-col overflow-hidden rounded-3xl border border-line glass-card text-ink">
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <div>
            <p className="text-[10px] uppercase tracking-[0.16em] text-muted">{nodeKey}</p>
            <h2 id="diagram-title" className="text-lg">
              {diagram?.name ?? "Workflow"}
            </h2>
          </div>
          <button type="button" onClick={onClose} className="rounded-full border border-line px-4 py-2 text-sm">
            Close
          </button>
        </header>
        {error ? <p className="px-4 pt-3 text-sm">{error}</p> : null}
        {notice ? <p className="px-4 pt-3 text-sm text-muted">{notice}</p> : null}
        <div className="grid min-h-0 flex-1 gap-4 overflow-auto p-4 lg:grid-cols-[minmax(0,1fr)_280px]">
          <div>
            <div className="relative overflow-hidden rounded-2xl border border-line">
              {diagram ? <img src={diagram.image} alt={`${nodeKey} diagram`} className="block w-full" /> : null}
              {diagram?.steps.map((step) => (
                <button
                  key={step.id}
                  type="button"
                  aria-label={step.title}
                  onClick={() => choose(step)}
                  className={`absolute border ${selected === step.id ? "border-ink bg-ink/20" : "border-transparent bg-transparent hover:border-ink/60"}`}
                  style={{ left: `${step.x}%`, top: `${step.y}%`, width: `${step.w}%`, height: `${step.h}%` }}
                />
              ))}
            </div>
          </div>
          <aside className="space-y-3">
            <ul className="max-h-64 space-y-1 overflow-auto">
              {diagram?.steps.map((step) => (
                <li key={step.id}>
                  <button
                    type="button"
                    onClick={() => choose(step)}
                    className={`w-full rounded-xl border px-2 py-1 text-left text-xs ${selected === step.id ? "border-ink" : "border-line"}`}
                  >
                    <span className="uppercase tracking-wide text-muted">{step.id}</span> {step.title}
                  </button>
                </li>
              ))}
            </ul>
            {active && draft ? (
              <form
                className="space-y-2"
                onSubmit={(event) => {
                  event.preventDefault();
                  void save();
                }}
              >
                <p className="text-sm">{active.title}</p>
                <label className="block text-xs text-muted">
                  Email
                  <input
                    value={draft.email}
                    onChange={(event) => setDraft({ ...draft, email: event.target.value })}
                    className="mt-1 w-full rounded-xl border border-line bg-transparent px-2 py-1 text-sm text-ink"
                  />
                </label>
                <label className="block text-xs text-muted">
                  Timeframe
                  <input
                    value={draft.timeframe}
                    onChange={(event) => setDraft({ ...draft, timeframe: event.target.value })}
                    className="mt-1 w-full rounded-xl border border-line bg-transparent px-2 py-1 text-sm text-ink"
                  />
                </label>
                <label className="block text-xs text-muted">
                  Delay seconds
                  <input
                    value={draft.delay_seconds ?? ""}
                    onChange={(event) =>
                      setDraft({ ...draft, delay_seconds: event.target.value === "" ? null : Number(event.target.value) })
                    }
                    className="mt-1 w-full rounded-xl border border-line bg-transparent px-2 py-1 text-sm text-ink"
                  />
                </label>
                <label className="block text-xs text-muted">
                  Notes
                  <textarea
                    value={draft.notes}
                    onChange={(event) => setDraft({ ...draft, notes: event.target.value })}
                    className="mt-1 h-20 w-full rounded-xl border border-line bg-transparent px-2 py-1 text-sm text-ink"
                  />
                </label>
                <button type="submit" className="rounded-full bg-accent-strong px-4 py-2 text-sm text-white">
                  Save step
                </button>
              </form>
            ) : null}
          </aside>
        </div>
      </div>
    </dialog>
  );
}
