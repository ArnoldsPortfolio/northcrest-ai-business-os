"use client";

import { useSession } from "@/features/shell/session-context";
import { api } from "@/lib/api";
import { type Connection, type Edge, type Node, type NodeChange, applyEdgeChanges } from "@xyflow/react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { projectEdges, projectFlow } from "../canvas/project";
import { canvasNodeForFocus } from "../canvas-focus";
import { applyCanvasChanges } from "../layout/drag";
import { needsLayout, tidyPositions } from "../layout/tidy";
import { canEditCanvas } from "../monitor/status";
import {
  type Autonomy,
  type GraphSnapshot,
  type SpecNode,
  type WorkflowSpec,
  connectNodes,
  diffSpecs,
  hasDownstream,
  placeFlowNode,
  policyError,
  removeNode,
  saveFailure,
} from "../spec/model";
import type { CatalogNode } from "../view-model";
import { AutonomyControl } from "./AutonomyControl";
import type { GraphNodeData } from "./GraphNode";
import { NodeCatalog } from "./NodeCatalog";
import { WorkflowCanvas } from "./WorkflowCanvas";

type WorkflowRecord = {
  id: string;
  name: string;
  status: string;
  version: number;
  spec: WorkflowSpec;
};

type VersionRow = { version: number; content_hash: string; created_at: string };
type LiveRun = { run_id: string | null; status: string; demo: boolean; steps: { id: string; status: string }[] };

const MANAGERS = new Set(["owner", "dispatcher", "platform_admin"]);

export function WorkflowEditor({ workflowId, focus = "" }: { workflowId: string; focus?: string }) {
  const router = useRouter();
  const { session } = useSession();
  const canEdit = MANAGERS.has(session.role);
  const admin = canEditCanvas(session.role);
  const [editing, setEditing] = useState(false);
  const [marks, setMarks] = useState<Record<string, string>>({});
  const [demoRun, setDemoRun] = useState(false);
  const [catalog, setCatalog] = useState<CatalogNode[]>([]);
  const [name, setName] = useState("Workflow");
  const [status, setStatus] = useState("draft");
  const [version, setVersion] = useState(0);
  const [specKey, setSpecKey] = useState("");
  const [nodes, setNodes] = useState<SpecNode[]>([]);
  const [edges, setEdges] = useState<WorkflowSpec["edges"]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [appendFrom, setAppendFrom] = useState<string | null>(null);
  const [catalogOpen, setCatalogOpen] = useState(false);
  const [versionsOpen, setVersionsOpen] = useState(false);
  const [versions, setVersions] = useState<VersionRow[]>([]);
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [conflict, setConflict] = useState("");
  const [compare, setCompare] = useState<string[]>([]);
  const [flowNodes, setFlowNodes] = useState<Node<GraphNodeData, "graph">[]>([]);
  const [flowEdges, setFlowEdges] = useState<Edge[]>([]);
  const [fitToken, setFitToken] = useState(0);
  const [pendingDelete, setPendingDelete] = useState<SpecNode | null>(null);
  const [undo, setUndo] = useState<GraphSnapshot | null>(null);
  const pendingMoves = useRef(new Map<string, { x: number; y: number }>());
  const moveTimer = useRef(0);
  const addFrom = useCallback((id: string) => {
    setAppendFrom(id);
    setCatalogOpen(true);
  }, []);

  useEffect(() => {
    let cancelled = false;
    Promise.all([api<{ items: CatalogNode[] }>("/v1/workflows/nodes"), api<WorkflowRecord>(`/v1/workflows/${workflowId}`)])
      .then(([nodeTypes, workflow]) => {
        if (cancelled) return;
        setCatalog(nodeTypes.items);
        applyRecord(workflow);
      })
      .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Could not open this workflow"));
    return () => {
      cancelled = true;
    };
  }, [workflowId]);

  const runnable = useMemo(() => new Map(catalog.map((item) => [item.id, item.runnable])), [catalog]);
  const issues = useMemo(() => nodeIssues(nodes, runnable), [nodes, runnable]);
  const outgoing = useMemo(() => new Set(edges.map((edge) => edge.source)), [edges]);
  const selectedNode = nodes.find((node) => node.id === selected) ?? null;
  const blocked = nodes.some((node) => policyError(node.policy));

  useEffect(() => {
    const structural = editing && status !== "active";
    setFlowNodes((current) => projectFlow(current, nodes, issues, outgoing, addFrom, { marks, allowAdd: structural }));
    setFlowEdges(projectEdges(edges));
  }, [addFrom, edges, issues, nodes, outgoing, marks, editing, status]);

  useEffect(() => {
    let stop = false;
    async function tick() {
      try {
        const live = await api<LiveRun>(`/v1/workflows/${workflowId}/live`);
        if (stop) return;
        setDemoRun(live.demo && live.status === "running");
        setMarks(Object.fromEntries(live.steps.map((step) => [step.id, step.status])));
      } catch {
        if (!stop) setMarks({});
      }
    }
    void tick();
    const timer = window.setInterval(() => void tick(), 2000);
    return () => {
      stop = true;
      window.clearInterval(timer);
    };
  }, [workflowId]);

  useEffect(() => {
    const timer = moveTimer;
    return () => window.clearTimeout(timer.current);
  }, []);

  function applyRecord(workflow: WorkflowRecord) {
    setName(workflow.name);
    setStatus(workflow.status);
    setVersion(workflow.version);
    setSpecKey(workflow.spec.key || "");
    const loadedNodes = workflow.spec.nodes.map(normalizeNode);
    const loadedEdges = workflow.spec.edges.map((edge) => ({ ...edge, label: edge.label || "" }));
    const arranged = needsLayout(loadedNodes) ? tidyPositions(loadedNodes, loadedEdges) : loadedNodes;
    setNodes(arranged);
    setEdges(loadedEdges);
    if (focus) {
      const wanted = canvasNodeForFocus(focus);
      const match = arranged.find((node) => node.node_key === wanted);
      if (match) setSelected(match.id);
    }
    setFitToken((token) => token + 1);
    setDirty(needsLayout(loadedNodes));
    setConflict("");
    setCompare([]);
    setUndo(null);
    setPendingDelete(null);
  }

  const flushMoves = useCallback(() => {
    const updates = pendingMoves.current;
    if (!updates.size) return;
    pendingMoves.current = new Map();
    setNodes((current) => current.map((node) => (updates.has(node.id) ? { ...node, ...updates.get(node.id) } : node)));
    setDirty(true);
  }, []);

  const onNodesChange = useCallback(
    (changes: NodeChange[]) => {
      const kept = changes.filter((change) => change.type !== "remove");
      setFlowNodes((current) => applyCanvasChanges(current, kept).nodes);
      for (const change of kept) {
        if (change.type !== "position" || change.dragging !== false || !change.position) continue;
        pendingMoves.current.set(change.id, { x: change.position.x, y: change.position.y });
      }
      if (!pendingMoves.current.size) return;
      window.clearTimeout(moveTimer.current);
      moveTimer.current = window.setTimeout(flushMoves, 200);
    },
    [flushMoves],
  );

  const onEdgesChange = useCallback((changes: Parameters<typeof applyEdgeChanges>[0]) => {
    setFlowEdges((current) => applyEdgeChanges(changes, current));
  }, []);

  function tidy() {
    const arranged = tidyPositions(nodes, edges);
    setNodes(arranged);
    setFitToken((token) => token + 1);
    setDirty(true);
  }

  function addNode(nodeKey: string, title: string, position: { x: number; y: number }) {
    const id = `${nodeKey.toLowerCase()}-${crypto.randomUUID().slice(0, 8)}`;
    setNodes((current) => placeFlowNode(current, nodeKey, title, position, id));
    setEdges((current) => (appendFrom ? connectNodes(current, appendFrom, id).edges : current));
    setSelected(id);
    setAppendFrom(null);
    setDirty(true);
    setError("");
  }

  function onConnect(connection: Connection) {
    if (!connection.source || !connection.target) return;
    const result = connectNodes(edges, connection.source, connection.target);
    if (result.error) {
      setError(result.error);
      return;
    }
    setEdges(result.edges);
    setDirty(true);
    setError("");
  }

  function requestDelete(node: SpecNode) {
    if (!admin || !editing || status === "active") return;
    if (node.kind === "start") {
      setError("The start step cannot be deleted.");
      return;
    }
    if (hasDownstream(edges, node.id)) {
      setPendingDelete(node);
      return;
    }
    commitDelete(node.id);
  }

  function commitDelete(id: string) {
    const result = removeNode(nodes, edges, id);
    if (!result.ok) {
      setError(result.error);
      setPendingDelete(null);
      return;
    }
    setUndo({ nodes, edges });
    setNodes(result.nodes);
    setEdges(result.edges);
    setSelected(null);
    setPendingDelete(null);
    setDirty(true);
    setError("");
    setNotice(result.asked ? "Node deleted. The automatic send now waits for approval." : "Node deleted");
  }

  function undoDelete() {
    if (!undo) return;
    setNodes(undo.nodes);
    setEdges(undo.edges);
    setUndo(null);
    setNotice("Restored the deleted step.");
    setDirty(true);
  }

  function setAutonomy(autonomy: Autonomy) {
    if (!selected || !admin || !editing || status === "active") return;
    setNodes((current) => current.map((node) => (node.id === selected ? { ...node, policy: { ...node.policy, autonomy } } : node)));
    setDirty(true);
  }

  async function save() {
    if (!admin || !editing) return;
    if (blocked) {
      setError("Fix the step marked in red before saving.");
      return;
    }
    setError("");
    try {
      const saved = await api<WorkflowRecord>(`/v1/workflows/${workflowId}`, {
        method: "PUT",
        body: JSON.stringify({ name, base_version: version, spec: { key: specKey, name, nodes, edges } }),
      });
      applyRecord(saved);
      setNotice("Saved.");
    } catch (reason) {
      const failure = saveFailure(reason instanceof Error ? reason.message : "");
      if (failure.conflict) {
        setConflict(failure.message);
        return;
      }
      setError(failure.message || "Save failed");
    }
  }

  async function reload() {
    const workflow = await api<WorkflowRecord>(`/v1/workflows/${workflowId}`);
    applyRecord(workflow);
    setNotice("Reloaded the latest version.");
  }

  async function showCompare() {
    const latest = await api<WorkflowRecord>(`/v1/workflows/${workflowId}`);
    const diff = diffSpecs({ key: specKey, name, nodes, edges }, latest.spec);
    const lines = [
      ...diff.added_nodes.map((title) => `Only on the server: ${title}`),
      ...diff.removed_nodes.map((title) => `Only in your draft: ${title}`),
      ...diff.changed_nodes.map((title) => `Changed: ${title}`),
    ];
    setCompare(lines.length ? lines : ["No step titles differ. Positions or settings might."]);
  }

  async function setActive(next: boolean) {
    setError("");
    try {
      const saved = await api<WorkflowRecord>(`/v1/workflows/${workflowId}/${next ? "activate" : "deactivate"}`, { method: "POST" });
      setStatus(saved.status);
      setNotice(saved.status === "active" ? "Active." : "Off. You can edit the draft.");
    } catch (reason) {
      const failure = saveFailure(reason instanceof Error ? reason.message : "");
      setError(failure.message);
    }
  }

  async function openVersions() {
    setVersionsOpen(true);
    const page = await api<{ items: VersionRow[] }>(`/v1/workflows/${workflowId}/versions`);
    setVersions(page.items);
  }

  async function rollback(target: number) {
    setError("");
    try {
      const saved = await api<WorkflowRecord>(`/v1/workflows/${workflowId}/rollback`, {
        method: "POST",
        body: JSON.stringify({ version: target, base_version: version }),
      });
      applyRecord(saved);
      setNotice(`Restored version ${target} as version ${saved.version}.`);
      setVersionsOpen(false);
    } catch (reason) {
      const failure = saveFailure(reason instanceof Error ? reason.message : "");
      if (failure.conflict) setConflict(failure.message);
      else setError(failure.message);
    }
  }

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target;
      if (target instanceof HTMLElement && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable))
        return;
      if (!editing) return;
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "z" && !event.shiftKey) {
        if (!undo) return;
        event.preventDefault();
        undoDelete();
        return;
      }
      if (event.key !== "Delete" && event.key !== "Backspace") return;
      if (!selectedNode) return;
      event.preventDefault();
      requestDelete(selectedNode);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const locked = status === "active";
  const structural = admin && editing && !locked;

  async function runDemo() {
    setError("");
    try {
      const live = await api<LiveRun>(`/v1/workflows/${workflowId}/demo`, { method: "POST" });
      setDemoRun(live.demo && live.status === "running");
      setMarks(Object.fromEntries(live.steps.map((step) => [step.id, step.status])));
      setNotice("Demo run. This is labeled in the run record.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not start a demo run");
    }
  }

  return (
    <div className="dark -mx-4 -mt-4 flex h-[calc(100dvh-8.5rem)] min-h-[520px] flex-col bg-[#111] text-[#f5f5f5] md:-mx-6 md:-mt-6 md:h-[calc(100dvh-4.75rem)]">
      <header className="flex flex-wrap items-center gap-2 border-b border-white/10 px-3 py-2">
        <input
          value={name}
          aria-label="Workflow name"
          readOnly={!structural}
          onChange={(event) => {
            setName(event.target.value);
            setDirty(true);
          }}
          className="min-w-40 flex-1 bg-transparent text-sm outline-none"
        />
        <span className="text-xs uppercase tracking-wide text-white/50">
          {editing ? "Editing" : "Monitor"} · v{version || "—"} · {status}
          {demoRun ? " · Demo run" : ""}
        </span>
        {admin ? (
          <button
            type="button"
            aria-pressed={editing}
            className="rounded-full border border-white/20 px-3 py-1 text-xs"
            onClick={() => setEditing((open) => !open)}
          >
            {editing ? "Done" : "Edit"}
          </button>
        ) : null}
        {admin ? (
          <button type="button" className="rounded-full border border-white/20 px-3 py-1 text-xs" onClick={() => void runDemo()}>
            Run demo
          </button>
        ) : null}
        <button type="button" className="rounded-full border border-white/20 px-3 py-1 text-xs" onClick={() => void openVersions()}>
          Versions
        </button>
        <button
          type="button"
          disabled={!structural || blocked}
          onClick={() => void save()}
          className="rounded-full bg-white px-3 py-1 text-xs text-black disabled:opacity-40"
        >
          Save
        </button>
        <label className="flex items-center gap-2 text-xs">
          <span>{status === "active" ? "Active" : "Inactive"}</span>
          <input
            type="checkbox"
            role="switch"
            aria-label="Workflow active"
            aria-checked={status === "active"}
            checked={status === "active"}
            onChange={(event) => void setActive(event.target.checked)}
            disabled={!canEdit}
          />
        </label>
        <span className="text-xs text-white/50">{dirty ? "Unsaved" : "Saved"}</span>
        <button type="button" className="rounded-full border border-white/20 px-3 py-1 text-xs" onClick={() => router.push("/workflows")}>
          Back
        </button>
      </header>
      {error ? (
        <p role="alert" className="mx-3 mt-2 rounded-xl border border-red-500/50 px-3 py-2 text-sm text-red-200">
          {error}
        </p>
      ) : null}
      {conflict ? (
        <div role="alert" className="mx-3 mt-2 flex flex-wrap items-center gap-2 rounded-xl border border-amber-400/50 px-3 py-2 text-sm">
          <p>{conflict}</p>
          <button type="button" className="rounded-full border border-white/20 px-3 py-1 text-xs" onClick={() => void reload()}>
            Reload
          </button>
          <button type="button" className="rounded-full border border-white/20 px-3 py-1 text-xs" onClick={() => void showCompare()}>
            Compare
          </button>
        </div>
      ) : null}
      {compare.length ? (
        <ul className="mx-3 mt-2 text-xs text-white/70">
          {compare.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      ) : null}
      {notice ? <p className="px-3 pt-2 text-xs text-white/50">{notice}</p> : null}
      {editing && locked ? <p className="px-3 pt-1 text-xs text-white/50">Turn the workflow off to move steps.</p> : null}
      {!editing ? <p className="px-3 pt-1 text-xs text-white/50">Monitor mode. Steps stay put. Pan and zoom still work.</p> : null}
      <div className="relative min-h-0 flex-1">
        <WorkflowCanvas
          nodes={flowNodes}
          edges={flowEdges}
          onNodesChange={structural ? onNodesChange : () => undefined}
          onEdgesChange={structural ? onEdgesChange : () => undefined}
          onConnect={structural ? onConnect : () => undefined}
          onDropNode={(nodeKey, title, position) => {
            if (structural) addNode(nodeKey, title || nodeKey, position);
          }}
          onSelect={setSelected}
          onTidy={tidy}
          fitToken={fitToken}
          editing={structural}
        />
        {!nodes.length ? (
          <div className="pointer-events-none absolute inset-0 grid place-items-center">
            <p className="max-w-sm text-center text-sm text-white/70">This canvas is empty. Open the step list and drag one on.</p>
          </div>
        ) : null}
        {structural ? (
          <button
            type="button"
            aria-label="Add a step"
            className="absolute right-3 top-3 z-10 grid h-9 w-9 place-items-center rounded-xl border border-white/20 bg-[#1b1b1b] text-lg"
            onClick={() => {
              setAppendFrom(null);
              setCatalogOpen((open) => !open);
            }}
          >
            +
          </button>
        ) : null}
        {catalogOpen ? (
          <NodeCatalog
            items={catalog}
            onPlace={(nodeKey, title) => {
              const anchor = nodes.find((node) => node.id === appendFrom);
              addNode(nodeKey, title, anchor ? { x: anchor.x + 220, y: anchor.y } : { x: 80 + nodes.length * 40, y: 120 });
              setCatalogOpen(false);
            }}
          />
        ) : null}
        {selectedNode ? (
          <aside className="absolute bottom-16 right-3 z-20 w-72 max-w-[calc(100%-1.5rem)] space-y-3 rounded-2xl border border-white/15 bg-[#161616] p-3 md:bottom-auto md:top-16">
            <h2 className="text-sm">{selectedNode.title}</h2>
            <p className="text-xs uppercase tracking-wide text-white/45">
              {selectedNode.node_key} · {selectedNode.kind}
            </p>
            {issues.get(selectedNode.id) ? (
              <p role="alert" className="text-sm text-red-300">
                {issues.get(selectedNode.id)}
              </p>
            ) : null}
            {structural ? <AutonomyControl policy={selectedNode.policy} onChange={setAutonomy} /> : null}
            {structural ? (
              <button
                type="button"
                className="rounded-full border border-white/20 px-3 py-1 text-xs disabled:opacity-40"
                disabled={selectedNode.kind === "start"}
                onClick={() => requestDelete(selectedNode)}
              >
                Delete step
              </button>
            ) : null}
            {selectedNode.kind === "start" ? <p className="text-xs text-white/50">The start step stays on the workflow.</p> : null}
          </aside>
        ) : null}
        {pendingDelete ? (
          <dialog
            open
            aria-labelledby="delete-title"
            className="z-30 w-full max-w-sm rounded-2xl border border-white/15 bg-[#161616] p-4 text-[#f5f5f5] backdrop:bg-black/50"
          >
            <h2 id="delete-title" className="text-sm">
              Delete {pendingDelete.title}?
            </h2>
            <p className="mt-2 text-sm text-white/70">Steps after this one will lose their connection to it.</p>
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                className="rounded-full border border-white/20 px-3 py-1 text-xs"
                onClick={() => setPendingDelete(null)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="rounded-full bg-white px-3 py-1 text-xs text-black"
                onClick={() => commitDelete(pendingDelete.id)}
              >
                Delete
              </button>
            </div>
          </dialog>
        ) : null}
        {undo ? (
          <output className="absolute bottom-16 left-1/2 z-30 flex -translate-x-1/2 items-center gap-3 rounded-full border border-white/20 bg-[#1b1b1b] px-4 py-2 text-sm">
            <span>Node deleted</span>
            <button type="button" className="underline" onClick={undoDelete}>
              Undo
            </button>
          </output>
        ) : null}
        {versionsOpen ? (
          <aside className="absolute bottom-16 left-3 z-20 w-64 rounded-2xl border border-white/15 bg-[#161616] p-3">
            <h2 className="text-xs uppercase tracking-[0.16em] text-white/50">Versions</h2>
            <ul className="mt-2 space-y-2 text-sm">
              {versions.map((item) => (
                <li key={item.version} className="flex items-center justify-between gap-2">
                  <span>v{item.version}</span>
                  <button type="button" className="text-xs underline" onClick={() => void rollback(item.version)}>
                    Restore
                  </button>
                </li>
              ))}
            </ul>
          </aside>
        ) : null}
      </div>
    </div>
  );
}

function normalizeNode(node: SpecNode): SpecNode {
  return {
    ...node,
    config: node.config ?? {},
    policy: {
      autonomy: node.policy?.autonomy ?? "manual",
      sends: node.policy?.sends ?? "none",
      after_node: node.policy?.after_node ?? "",
      after_result: node.policy?.after_result ?? "",
    },
  };
}

function nodeIssues(nodes: SpecNode[], runnable: Map<string, boolean>): Map<string, string> {
  const issues = new Map<string, string>();
  for (const node of nodes) {
    const policy = policyError(node.policy);
    if (policy) issues.set(node.id, policy);
    else if (node.kind === "flow" && runnable.get(node.node_key) === false) {
      issues.set(node.id, "This step can't run yet. You can keep it on the draft.");
    }
  }
  return issues;
}
