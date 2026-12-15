/** @vitest-environment happy-dom */

import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { type SpecEdge, type SpecNode, connectNodes, placeFlowNode } from "../spec/model";
import { WorkflowCanvas } from "./WorkflowCanvas";

vi.mock("@xyflow/react", () => ({
  ReactFlow: (props: {
    nodes: Array<{ id: string; data: { title: string } }>;
    onDrop?: (event: React.DragEvent) => void;
    onConnect?: (connection: { source?: string; target?: string }) => void;
  }) => (
    <div data-testid="workflow-drop" onDrop={(event) => props.onDrop?.(event)}>
      {props.nodes.map((node) => (
        <p key={node.id}>{node.data.title}</p>
      ))}
      <button type="button" onClick={() => props.onConnect?.({ source: props.nodes[0]?.id, target: props.nodes[1]?.id })}>
        Connect
      </button>
    </div>
  ),
  ReactFlowProvider: ({ children }: { children: React.ReactNode }) => children,
  Background: () => null,
  useReactFlow: () => ({
    screenToFlowPosition: (point: { x: number; y: number }) => point,
    fitView: () => Promise.resolve(),
    zoomIn: () => Promise.resolve(),
    zoomOut: () => Promise.resolve(),
  }),
  applyNodeChanges: (_changes: unknown, nodes: unknown) => nodes,
}));

function transfer(nodeKey: string, title: string) {
  return {
    getData: (type: string) => (type === "application/northcrest-node" ? nodeKey : title),
    dropEffect: "move",
    effectAllowed: "move",
  };
}

function Host() {
  const [nodes, setNodes] = useState<SpecNode[]>([]);
  const [edges, setEdges] = useState<SpecEdge[]>([]);
  return (
    <>
      <WorkflowCanvas
        nodes={nodes.map((node) => ({
          id: node.id,
          type: "graph" as const,
          position: { x: node.x, y: node.y },
          data: { title: node.title, subtitle: node.kind, kind: node.kind, issue: "", showAdd: false },
        }))}
        edges={edges.map((edge) => ({ id: `${edge.source}-${edge.target}`, source: edge.source, target: edge.target }))}
        onNodesChange={() => undefined}
        onEdgesChange={() => undefined}
        onSelect={() => undefined}
        onTidy={() => undefined}
        fitToken={0}
        editing
        onConnect={(connection) => setEdges(connectNodes(edges, connection.source ?? "", connection.target ?? "").edges)}
        onDropNode={(nodeKey, title, position) =>
          setNodes((current) => placeFlowNode(current, nodeKey, title, position, `id-${current.length + 1}`))
        }
      />
      <p data-testid="edges">{edges.length}</p>
    </>
  );
}

describe("canvas drop and connect", () => {
  it("adds a node on drop and an edge on connect", () => {
    render(<Host />);
    const canvas = screen.getByTestId("workflow-drop");
    fireEvent.drop(canvas, { dataTransfer: transfer("F1", "Lead capture and routing"), clientX: 20, clientY: 40 });
    fireEvent.drop(canvas, { dataTransfer: transfer("F2", "Speed-to-lead"), clientX: 200, clientY: 40 });
    expect(screen.getByText("Lead capture and routing")).toBeTruthy();
    expect(screen.getByText("Speed-to-lead")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Connect" }));
    expect(screen.getByTestId("edges").textContent).toBe("1");
  });
});
