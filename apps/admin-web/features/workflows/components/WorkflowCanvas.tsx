"use client";

import {
  Background,
  type Connection,
  Controls,
  type Edge,
  type Node,
  type NodeProps,
  ReactFlow,
  ReactFlowProvider,
  addEdge,
  useEdgesState,
  useNodesState,
  useReactFlow,
} from "@xyflow/react";
import { useCallback, useEffect, useState } from "react";
import { NodeHandles } from "../studio/NodeHandles";
import { StudioEdge } from "../studio/StudioEdge";
import { StudioNode } from "../studio/StudioNode";
import "@xyflow/react/dist/style.css";

export type FlowNodeData = {
  nodeKey: string;
  label: string;
  config: Record<string, string | number | boolean>;
  sector?: string;
  accent?: string;
  subtitle?: string;
  status?: "running" | "waiting" | "error" | "idle";
  live?: boolean;
};

type FlowNode = Node<FlowNodeData, "flow" | "studio">;

export function FlowCard({ data, isConnectable }: NodeProps<FlowNode>) {
  return (
    <div className="relative min-w-40 rounded-2xl border border-line bg-[var(--card)] px-3 py-2 text-ink shadow-sm">
      <NodeHandles connectable={isConnectable} />
      <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">{data.nodeKey}</p>
      <p className="text-sm">{data.label}</p>
    </div>
  );
}

const nodeTypes = { flow: FlowCard, studio: StudioNode };
const edgeTypes = { studio: StudioEdge };

type CanvasProps = {
  nodes: FlowNode[];
  edges: Edge[];
  onNodesChange: ReturnType<typeof useNodesState<FlowNode>>[2];
  onEdgesChange: ReturnType<typeof useEdgesState<Edge>>[2];
  onConnect: (connection: Connection) => void;
  onSelect: (id: string | null) => void;
  onDropNode: (nodeKey: string, label: string, position: { x: number; y: number }) => void;
};

function CanvasSurface(props: CanvasProps) {
  const flow = useReactFlow();
  const [colorMode, setColorMode] = useState<"dark" | "light">("dark");
  useEffect(() => {
    const root = document.documentElement;
    const read = () => setColorMode(root.classList.contains("dark") ? "dark" : "light");
    read();
    const observer = new MutationObserver(read);
    observer.observe(root, { attributes: true, attributeFilter: ["class"] });
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    if (!props.nodes.length) return;
    const handle = window.setTimeout(() => {
      void flow.fitView({ padding: 0.16, duration: 0 });
    }, 40);
    return () => window.clearTimeout(handle);
  }, [flow, props.nodes]);
  const onDragOver = useCallback((event: React.DragEvent) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
  }, []);
  const onDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault();
      const nodeKey = event.dataTransfer.getData("application/northcrest-node");
      const label = event.dataTransfer.getData("application/northcrest-label");
      if (!nodeKey) return;
      const position = flow.screenToFlowPosition({ x: event.clientX, y: event.clientY });
      props.onDropNode(nodeKey, label, position);
    },
    [flow, props],
  );

  return (
    <ReactFlow
      nodes={props.nodes}
      edges={props.edges}
      onNodesChange={props.onNodesChange}
      onEdgesChange={props.onEdgesChange}
      onConnect={props.onConnect}
      onDrop={onDrop}
      onDragOver={onDragOver}
      nodeTypes={nodeTypes}
      edgeTypes={edgeTypes}
      onNodeClick={(_event, node) => props.onSelect(node.id)}
      onPaneClick={() => props.onSelect(null)}
      fitView
      colorMode={colorMode}
      proOptions={{ hideAttribution: false }}
      className="workflow-canvas bg-[var(--card)]"
    >
      <Background gap={16} />
      <Controls showInteractive={false} />
    </ReactFlow>
  );
}

export function WorkflowCanvas(props: CanvasProps) {
  return (
    <ReactFlowProvider>
      <div className="h-[640px] overflow-hidden rounded-3xl border border-line">
        <CanvasSurface {...props} />
      </div>
    </ReactFlowProvider>
  );
}

export function connectEdges(edges: Edge[], connection: Connection): Edge[] {
  return addEdge({ ...connection, id: `${connection.source}-${connection.target}` }, edges);
}

export type { Edge, FlowNode };
export { useEdgesState, useNodesState };
