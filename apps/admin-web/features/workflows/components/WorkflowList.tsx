"use client";

import { api } from "@/lib/api";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { type ListedWorkflow, arrangeWorkflows } from "../monitor/pins";
import { ModuleDesk } from "./ModuleDesk";

type WorkflowSummary = ListedWorkflow;

export function WorkflowList() {
  const router = useRouter();
  const [items, setItems] = useState<WorkflowSummary[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api<{ items: WorkflowSummary[] }>("/v1/workflows")
      .then((page) => setItems(page.items))
      .catch((reason: Error) => setError(reason.message));
  }, []);

  async function create() {
    setError("");
    try {
      const created = await api<WorkflowSummary>("/v1/workflows", {
        method: "POST",
        body: JSON.stringify({ name: "New workflow", nodes: [], edges: [] }),
      });
      router.push(`/workflows/${created.id}`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create a workflow");
    }
  }

  return (
    <div>
      <div className="mb-4 flex items-center justify-between gap-3">
        <div>
          <h1 className="display text-4xl">Workflows</h1>
          <p className="mt-1 text-sm text-muted">F1 runs on the canvas. F2–F23 are modules a North Crest admin turns on per company.</p>
        </div>
        <button type="button" onClick={() => void create()} className="rounded-full bg-ink px-4 py-2 text-sm text-paper">
          New workflow
        </button>
      </div>
      {error ? <p className="mb-3 rounded-2xl border border-line px-3 py-2 text-sm">{error}</p> : null}
      <PinnedAgents items={items} />
      <ModuleDesk />
      {items.length === 0 ? (
        <p className="rounded-3xl border border-dashed border-line p-6 text-sm text-muted">
          No workflows yet. Create one and drop F1 on the canvas.
        </p>
      ) : null}
      <ul className="grid gap-3 md:grid-cols-2">
        {arrangeWorkflows(items).rest.map((item) => (
          <li key={item.id}>
            <a href={`/workflows/${item.id}`} className="block rounded-3xl border border-line bg-[var(--card)] p-4">
              <p className="text-lg">{item.name}</p>
              <p className="mt-1 text-xs uppercase tracking-wide text-muted">
                {item.status} · revision {item.revision}
              </p>
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}

function PinnedAgents({ items }: { items: WorkflowSummary[] }) {
  const { pinned } = arrangeWorkflows(items);
  return (
    <section className="mb-6" aria-label="Main agents">
      <h2 className="mb-2 text-xs font-semibold uppercase tracking-[0.16em] text-muted">Main agents</h2>
      <ul className="grid gap-3 md:grid-cols-3">
        {pinned.map((agent) => (
          <li key={agent.key}>
            {agent.available && "href" in agent ? (
              <a href={agent.href} className="block rounded-3xl border border-ink bg-[var(--card)] p-4">
                <p className="text-lg">{agent.title}</p>
                <p className="mt-1 text-xs uppercase tracking-wide text-muted">Open</p>
              </a>
            ) : agent.available ? (
              <a href={`/workflows/${agent.workflow.id}`} className="block rounded-3xl border border-ink bg-[var(--card)] p-4">
                <p className="text-lg">{agent.title}</p>
                <p className="mt-1 text-xs uppercase tracking-wide text-muted">
                  {agent.workflow.status} · revision {agent.workflow.revision}
                </p>
              </a>
            ) : (
              <div className="rounded-3xl border border-ink bg-[var(--card)] p-4">
                <p className="text-lg">{agent.title}</p>
                <p className="mt-1 text-xs uppercase tracking-wide text-muted">Coming soon</p>
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
