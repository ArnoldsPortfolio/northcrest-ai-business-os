"use client";

import { useSession } from "@/features/shell/session-context";
import { api } from "@/lib/api";
import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { canvasNodeForFocus } from "../canvas-focus";
import { NodeInspector } from "../studio/NodeInspector";
import { sectorColor } from "../studio/sectors";
import { type PillStatus, stepStatus } from "../studio/status";
import { type CatalogNode, SAMPLE_LEAD, configFields, paletteItems } from "../view-model";
import { DiagramView } from "./DiagramView";
import { type ModuleInfo, ModulePanel } from "./ModuleDesk";
import { type Edge, type FlowNode, WorkflowCanvas, connectEdges, useEdgesState, useNodesState } from "./WorkflowCanvas";
import { WorkflowPicker } from "./WorkflowPicker";

const IsoView = dynamic(() => import("../studio/IsoView").then((mod) => mod.IsoView), { ssr: false });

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

export function WorkflowEditor({ workflowId, focus = "" }: { workflowId: string; focus?: string }) {
  const router = useRouter();
  const { session } = useSession();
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
  const [diagramKey, setDiagramKey] = useState<string | null>(null);
  const [diagramStep, setDiagramStep] = useState<string | null>(null);
  const [selectedFlow, setSelectedFlow] = useState(() => canvasNodeForFocus(focus));
  const [moduleFlags, setModuleFlags] = useState<Record<string, ModuleInfo>>({});
  const [viewMode, setViewMode] = useState<"2d" | "3d">("2d");
  const [live, setLive] = useState(false);
  const [graph, setGraph] = useState<{
    steps: Array<{ id: string; title: string; kind: string; x: number; y: number }>;
    edges: Array<{ source: string; target: string; label: string }>;
  }>({ steps: [], edges: [] });
  const [viewNodes, setViewNodes, onViewNodesChange] = useNodesState<FlowNode>([]);
  const [viewEdges, setViewEdges, onViewEdgesChange] = useEdgesState<Edge>([]);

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

  useEffect(() => {
    let cancelled = false;
    api<{
      steps: Array<{ id: string; title: string; kind: string; x: number; y: number }>;
      edges: Array<{ source: string; target: string; label: string }>;
    }>(`/v1/workflows/${workflowId}/diagrams/${selectedFlow}`)
      .then((loaded) => {
        if (cancelled) return;
        setGraph(loaded);
      })
      .catch((reason: Error) => setError(reason.message));
    return () => {
      cancelled = true;
    };
  }, [selectedFlow, workflowId]);

  const sector = palette.find((item) => item.id === selectedFlow)?.department ?? "Operations";
  const accent = sectorColor(sector);

  useEffect(() => {
    setViewNodes(
      graph.steps.map((step) => ({
        id: step.id,
        type: "studio" as const,
        position: { x: step.x * 16, y: step.y * 8 },
        data: {
          nodeKey: step.id,
          label: step.title,
          config: {},
          sector,
          accent,
          subtitle: step.kind,
          status: stepStatus(step.id, runs, live) as PillStatus,
          live,
        },
      })),
    );
    setViewEdges(
      graph.edges.map((edge) => ({
        id: `${edge.source}-${edge.target}-${edge.label}`,
        source: edge.source,
        target: edge.target,
        label: edge.label || undefined,
        type: "studio",
      })),
    );
  }, [accent, graph, live, runs, sector, setViewEdges, setViewNodes]);

  useEffect(() => {
    api<{ items: ModuleInfo[] }>("/v1/workflows/modules")
      .then((page) => setModuleFlags(Object.fromEntries(page.items.map((item) => [item.id, item]))))
      .catch((reason: Error) => setError(reason.message));
  }, []);

  async function toggleModule(id: string, next: boolean) {
    setError("");
    try {
      const saved = await api<ModuleInfo>(`/v1/platform/workflow-modules/${session.activeTenantId}/${id}`, {
        method: "PUT",
        body: JSON.stringify({ enabled: next }),
      });
      setModuleFlags((current) => ({ ...current, [id]: { ...current[id], enabled: saved.enabled } }));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not change the module");
    }
  }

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
      <WorkflowPicker
        items={palette}
        selected={selectedFlow}
        enabled={Object.fromEntries(Object.values(moduleFlags).map((item) => [item.id, item.enabled]))}
        canToggle={session.role === "platform_admin"}
        onToggle={(id, next) => void toggleModule(id, next)}
        onSelect={(nodeKey) => {
          setSelectedFlow(nodeKey);
          setDiagramKey(null);
        }}
      />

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
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <div className="flex rounded-full border border-line p-0.5 text-xs">
            <button
              type="button"
              aria-pressed={viewMode === "2d"}
              onClick={() => setViewMode("2d")}
              className={`rounded-full px-3 py-1 ${viewMode === "2d" ? "bg-ink text-paper" : ""}`}
            >
              2D
            </button>
            <button
              type="button"
              aria-pressed={viewMode === "3d"}
              onClick={() => setViewMode("3d")}
              className={`rounded-full px-3 py-1 ${viewMode === "3d" ? "bg-ink text-paper" : ""}`}
            >
              3D
            </button>
          </div>
          <button
            type="button"
            aria-pressed={live}
            onClick={() => setLive((value) => !value)}
            className={`rounded-full border px-3 py-1 text-xs ${live ? "border-emerald-400 text-emerald-300" : "border-line"}`}
          >
            Live
          </button>
        </div>
        {viewMode === "3d" ? (
          <IsoView
            steps={graph.steps.map((step) => ({
              id: step.id,
              title: step.title,
              x: step.x,
              y: step.y,
              live: live && stepStatus(step.id, runs, true) === "running",
            }))}
            edges={graph.edges.map((edge) => ({ source: edge.source, target: edge.target }))}
            department={sector}
            onSelect={(id) => {
              setSelected(id);
              setDiagramStep(id);
            }}
          />
        ) : (
          <WorkflowCanvas
            nodes={viewNodes}
            edges={viewEdges}
            onNodesChange={onViewNodesChange}
            onEdgesChange={onViewEdgesChange}
            onConnect={(connection) => setViewEdges((current) => connectEdges(current, connection))}
            onSelect={(id) => {
              setSelected(id);
              setDiagramStep(id);
            }}
            onDropNode={dropNode}
          />
        )}
      </section>

      <aside className="space-y-3">
        {moduleFlags[selectedFlow] ? (
          <ModulePanel
            module={moduleFlags[selectedFlow]}
            canToggle={session.role === "platform_admin"}
            onToggle={(id, next) => void toggleModule(id, next)}
          />
        ) : null}
        {graph.steps.find((step) => step.id === selected) ? (
          <NodeInspector
            stepId={selected ?? ""}
            title={graph.steps.find((step) => step.id === selected)?.title ?? ""}
            kind={graph.steps.find((step) => step.id === selected)?.kind ?? ""}
            owner={sector}
            inputs={graph.edges.filter((edge) => edge.target === selected).map((edge) => edge.source)}
            outputs={graph.edges.filter((edge) => edge.source === selected).map((edge) => edge.target)}
            runs={runs}
            onOpenDiagram={() => setDiagramKey(selectedFlow)}
          />
        ) : null}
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
        <section id="run-history" className="rounded-3xl border border-line bg-[var(--card)] p-3">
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
      {diagramKey ? (
        <DiagramView workflowId={workflowId} nodeKey={diagramKey} initialStep={diagramStep} onClose={() => setDiagramKey(null)} />
      ) : null}
    </div>
  );
}
