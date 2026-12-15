"use client";

import {
  Background,
  type Connection,
  type Edge,
  type Node,
  type NodeChange,
  type NodeProps,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
} from "@xyflow/react";
import { useCallback, useEffect, useState } from "react";
import { NodeHandles } from "../studio/NodeHandles";
import { GraphNode, type GraphNodeData } from "./GraphNode";
import "@xyflow/react/dist/style.css";

export type FlowNodeData = {
  nodeKey: string;
  label: string;
  config: Record<string, string | number | boolean>;
};

type LegacyNode = Node<FlowNodeData, "flow">;

export function FlowCard({ data, isConnectable }: NodeProps<LegacyNode>) {
  return (
    <div className="relative min-w-40 rounded-2xl border border-line bg-[var(--card)] px-3 py-2 text-ink shadow-sm">
      <NodeHandles connectable={isConnectable} />
      <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">{data.nodeKey}</p>
      <p className="text-sm">{data.label}</p>
    </div>
  );
}

const nodeTypes = { flow: FlowCard, graph: GraphNode };

type CanvasProps = {
  nodes: Node<GraphNodeData, "graph">[];
  edges: Edge[];
  onNodesChange: (changes: NodeChange[]) => void;
  onConnect: (connection: Connection) => void;
  onDropNode: (nodeKey: string, title: string, position: { x: number; y: number }) => void;
  onSelect: (id: string | null) => void;
};

function CanvasSurface(props: CanvasProps) {
  const flow = useReactFlow();
  useEffect(() => {
    if (!props.nodes.length) return;
    const handle = window.setTimeout(() => {
      void flow.fitView({ padding: 0.18, duration: 0 });
    }, 180);
    return () => window.clearTimeout(handle);
  }, [flow, props.nodes.length]);
  const onDragOver = useCallback((event: React.DragEvent) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
  }, []);
  const onDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault();
      const nodeKey = event.dataTransfer.getData("application/northcrest-node");
      const title = event.dataTransfer.getData("application/northcrest-label");
      if (!nodeKey) return;
      props.onDropNode(nodeKey, title, flow.screenToFlowPosition({ x: event.clientX, y: event.clientY }));
    },
    [flow, props],
  );
  return (
    <ReactFlow
      nodes={props.nodes}
      edges={props.edges}
      onNodesChange={props.onNodesChange}
      onConnect={props.onConnect}
      onDrop={onDrop}
      onDragOver={onDragOver}
      nodeTypes={nodeTypes}
      onNodeClick={(_event, node) => props.onSelect(node.id)}
      onPaneClick={() => props.onSelect(null)}
      fitView
      style={{ width: "100%", height: "100%" }}
      colorMode="dark"
      proOptions={{ hideAttribution: false }}
      className="bg-[#0e0e0e]"
      aria-label="Workflow canvas"
    >
      <Background gap={18} color="#3a3a3a" />
      <CanvasControls />
    </ReactFlow>
  );
}

function CanvasControls() {
  const flow = useReactFlow();
  return (
    <div className="absolute bottom-3 left-3 z-10 flex gap-1">
      <button
        type="button"
        className="rounded-lg border border-white/20 bg-[#1b1b1b] px-2 py-1 text-xs text-white"
        onClick={() => void flow.fitView()}
      >
        Fit
      </button>
      <button
        type="button"
        aria-label="Zoom in"
        className="rounded-lg border border-white/20 bg-[#1b1b1b] px-2 py-1 text-xs text-white"
        onClick={() => void flow.zoomIn()}
      >
        +
      </button>
      <button
        type="button"
        aria-label="Zoom out"
        className="rounded-lg border border-white/20 bg-[#1b1b1b] px-2 py-1 text-xs text-white"
        onClick={() => void flow.zoomOut()}
      >
        −
      </button>
    </div>
  );
}

export function WorkflowCanvas(props: CanvasProps) {
  return (
    <ReactFlowProvider>
      <div className="absolute inset-0" data-testid="workflow-canvas">
        <CanvasSurface {...props} />
      </div>
    </ReactFlowProvider>
  );
}

export type { Edge };
