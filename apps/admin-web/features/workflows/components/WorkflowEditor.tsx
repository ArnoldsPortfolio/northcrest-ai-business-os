"use client";

import { api } from "@/lib/api";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { type CatalogNode, SAMPLE_LEAD, configFields, paletteItems } from "../view-model";
import { type Edge, type FlowNode, WorkflowCanvas, connectEdges, useEdgesState, useNodesState } from "./WorkflowCanvas";

type WorkflowRecord = {
  id: string;
  name: string;
  status: string;
  nodes: Array<{
    instance_key: string;
    node_key: string;
    config: Record<string, string | number | boolean>;
    position_x: number;
    position_y: number;
  }>;
  edges: Array<{ source_key: string; target_key: string }>;
};

type RunRecord = {
  id: string;
  status: string;
  handoff_target: string;
  error: string;
  output: { routing_decision?: { target?: string; channel?: string }; lead_id?: string; score?: number | null; trace?: string[] };
  steps?: Array<{ id: string; node_key: string; status: string; attempt: number; error: string }>;
};

export function WorkflowEditor({ workflowId }: { workflowId: string }) {
  const router = useRouter();
  const [catalog, setCatalog] = useState<CatalogNode[]>([]);
  const [name, setName] = useState("Workflow");
  const [status, setStatus] = useState("draft");
  const [nodes, setNodes, onNodesChange] = useNodesState<FlowNode>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [payload, setPayload] = useState(JSON.stringify(SAMPLE_LEAD, null, 2));
  const [runs, setRuns] = useState<RunRecord[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const palette = useMemo(() => paletteItems(catalog), [catalog]);
  const selectedNode = nodes.find((node) => node.id === selected) ?? null;
  const selectedType = catalog.find((item) => item.id === selectedNode?.data.nodeKey);

  useEffect(() => {
    let cancelled = false;
    Promise.all([api<{ items: CatalogNode[] }>("/v1/workflows/nodes"), api<WorkflowRecord>(`/v1/workflows/${workflowId}`)])
      .then(([nodeTypes, workflow]) => {
        if (cancelled) return;
        setCatalog(nodeTypes.items);
        setName(workflow.name);
        setStatus(workflow.status);
        const names = new Map(nodeTypes.items.map((item) => [item.id, item.name]));
        setNodes(
          workflow.nodes.map((node) => ({
            id: node.instance_key,
            type: "flow",
            position: { x: node.position_x, y: node.position_y },
            data: { nodeKey: node.node_key, label: names.get(node.node_key) ?? node.node_key, config: node.config ?? {} },
          })),
        );
        setEdges(
          workflow.edges.map((edge) => ({ id: `${edge.source_key}-${edge.target_key}`, source: edge.source_key, target: edge.target_key })),
        );
      })
      .catch((reason: Error) => setError(reason.message));
    return () => {
      cancelled = true;
    };
  }, [setEdges, setNodes, workflowId]);

  const refreshRuns = useCallback(() => {
    api<{ items: RunRecord[] }>(`/v1/workflows/${workflowId}/runs?limit=8`)
      .then((page) => setRuns(page.items))
      .catch((reason: Error) => setError(reason.message));
  }, [workflowId]);

  useEffect(() => {
    refreshRuns();
  }, [refreshRuns]);

  function dropNode(nodeKey: string, label: string, position: { x: number; y: number }) {
    const id = `${nodeKey.toLowerCase()}-${crypto.randomUUID().slice(0, 8)}`;
    setNodes((current) => [...current, { id, type: "flow", position, data: { nodeKey, label, config: {} } }]);
    setSelected(id);
  }

  async function save() {
    setError("");
    try {
      const saved = await api<WorkflowRecord>(`/v1/workflows/${workflowId}`, {
        method: "PUT",
        body: JSON.stringify({
          name,
          nodes: nodes.map((node) => ({
            instance_key: node.id,
            node_key: node.data.nodeKey,
            config: node.data.config,
            position_x: node.position.x,
            position_y: node.position.y,
          })),
          edges: edges.map((edge) => ({ source_key: edge.source, target_key: edge.target })),
        }),
      });
      setStatus(saved.status);
      setNotice("Saved. Activate it before a run.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Save failed");
    }
  }

  async function setActive(next: "activate" | "deactivate") {
    setError("");
    try {
      const saved = await api<WorkflowRecord>(`/v1/workflows/${workflowId}/${next}`, { method: "POST" });
      setStatus(saved.status);
      setNotice(saved.status === "active" ? "Active." : "Inactive.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not change status");
    }
  }

  async function run() {
    setError("");
    try {
      const input = JSON.parse(payload) as Record<string, unknown>;
      const result = await api<RunRecord>(`/v1/workflows/${workflowId}/runs`, {
        method: "POST",
        body: JSON.stringify({ idempotency_key: crypto.randomUUID(), input }),
      });
      setNotice(`Run ${result.status}.`);
      refreshRuns();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Run failed");
    }
  }

  function patchConfig(key: string, value: string | number | boolean) {
    if (!selected) return;
    setNodes((current) =>
      current.map((node) =>
        node.id === selected ? { ...node, data: { ...node.data, config: { ...node.data.config, [key]: value } } } : node,
      ),
    );
  }

  return (
    <div className="grid gap-4 xl:grid-cols-[220px_minmax(0,1fr)_280px]">
      <aside className="rounded-3xl border border-line bg-[var(--card)] p-3">
        <h2 className="mb-2 text-xs font-semibold uppercase tracking-[0.16em] text-muted">Palette</h2>
        <ul className="max-h-[640px] space-y-2 overflow-auto">
          {palette.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                draggable={item.enabled}
                disabled={!item.enabled}
                onDragStart={(event) => {
                  event.dataTransfer.setData("application/northcrest-node", item.id);
                  event.dataTransfer.setData("application/northcrest-label", item.name);
                  event.dataTransfer.effectAllowed = "move";
                }}
                className="w-full rounded-2xl border border-line px-3 py-2 text-left text-sm disabled:cursor-not-allowed disabled:opacity-50"
              >
                <span className="block text-[10px] uppercase tracking-[0.14em] text-muted">{item.id}</span>
                <span className="block">{item.name}</span>
                <span className="mt-1 inline-block rounded-full border border-line px-2 py-0.5 text-[10px] uppercase tracking-wide">
                  {item.badge}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </aside>

      <section>
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            className="rounded-full border border-line bg-transparent px-4 py-2 text-sm"
            aria-label="Workflow name"
          />
          <span className="rounded-full border border-line px-3 py-1 text-xs uppercase tracking-wide">{status}</span>
          <button type="button" onClick={() => void save()} className="rounded-full border border-line px-4 py-2 text-sm">
            Save
          </button>
          <button type="button" onClick={() => void setActive("activate")} className="rounded-full bg-ink px-4 py-2 text-sm text-paper">
            Activate
          </button>
          <button type="button" onClick={() => void setActive("deactivate")} className="rounded-full border border-line px-4 py-2 text-sm">
            Deactivate
          </button>
          <button type="button" onClick={() => router.push("/workflows")} className="rounded-full border border-line px-4 py-2 text-sm">
            Back
          </button>
        </div>
        {error ? <p className="mb-3 rounded-2xl border border-line px-3 py-2 text-sm">{error}</p> : null}
        {notice ? <p className="mb-3 text-sm text-muted">{notice}</p> : null}
        <WorkflowCanvas
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onConnect={(connection) => setEdges((current) => connectEdges(current, connection))}
          onSelect={setSelected}
          onDropNode={dropNode}
        />
      </section>

      <aside className="space-y-3">
        <section className="rounded-3xl border border-line bg-[var(--card)] p-3">
          <h2 className="mb-2 text-xs font-semibold uppercase tracking-[0.16em] text-muted">Config</h2>
          {selectedNode && selectedType ? (
            <div className="space-y-2">
              <p className="text-sm">{selectedNode.data.label}</p>
              {configFields(selectedType.config_schema).map((field) => (
                <label key={field.key} className="block text-xs text-muted">
                  {field.label}
                  <input
                    className="mt-1 w-full rounded-xl border border-line bg-transparent px-2 py-1 text-sm text-ink"
                    value={String(selectedNode.data.config[field.key] ?? "")}
                    onChange={(event) =>
                      patchConfig(
                        field.key,
                        field.type === "boolean"
                          ? event.target.value === "true"
                          : field.type === "integer" || field.type === "number"
                            ? Number(event.target.value)
                            : event.target.value,
                      )
                    }
                  />
                </label>
              ))}
            </div>
          ) : (
            <p className="text-sm text-muted">Select a node to edit its config.</p>
          )}
        </section>
        <section className="rounded-3xl border border-line bg-[var(--card)] p-3">
          <h2 className="mb-2 text-xs font-semibold uppercase tracking-[0.16em] text-muted">Test run</h2>
          <textarea
            value={payload}
            onChange={(event) => setPayload(event.target.value)}
            className="h-36 w-full rounded-2xl border border-line bg-transparent p-2 font-mono text-xs"
            aria-label="Test payload"
          />
          <button type="button" onClick={() => void run()} className="mt-2 rounded-full bg-ink px-4 py-2 text-sm text-paper">
            Run
          </button>
        </section>
        <section className="rounded-3xl border border-line bg-[var(--card)] p-3">
          <h2 className="mb-2 text-xs font-semibold uppercase tracking-[0.16em] text-muted">Run history</h2>
          {runs.length === 0 ? <p className="text-sm text-muted">No runs yet.</p> : null}
          <ul className="space-y-2">
            {runs.map((run) => (
              <li key={run.id} className="rounded-2xl border border-line p-2 text-xs">
                <p className="uppercase tracking-wide">{run.status}</p>
                {run.handoff_target ? <p>Handoff {run.handoff_target}</p> : null}
                {run.output?.routing_decision?.target ? (
                  <p>
                    Route {run.output.routing_decision.target} · {run.output.routing_decision.channel}
                  </p>
                ) : null}
                {run.output?.trace?.length ? <p className="break-words">{run.output.trace.join(" → ")}</p> : null}
                {run.error ? <p>{run.error}</p> : null}
                <ol className="mt-1 space-y-1">
                  {(run.steps ?? []).map((step) => (
                    <li key={step.id}>
                      {step.node_key} · {step.status} · attempt {step.attempt}
                    </li>
                  ))}
                </ol>
              </li>
            ))}
          </ul>
        </section>
      </aside>
    </div>
  );
}
