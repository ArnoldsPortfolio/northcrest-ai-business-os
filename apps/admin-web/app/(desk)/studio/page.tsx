"use client";

import { type StudioEdge, type StudioNode, layoutNodes } from "@/components/flow-stage";
import { api } from "@/lib/api";
import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";

const FlowStage = dynamic(() => import("@/components/flow-stage").then((mod) => mod.FlowStage), { ssr: false });

export default function StudioPage() {
  const [nodes, setNodes] = useState<StudioNode[]>([]);
  const [edges, setEdges] = useState<StudioEdge[]>([]);
  const [mode, setMode] = useState<"3d" | "2d">("3d");
  const [selected, setSelected] = useState<string>("f1");
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 40, y: 40 });

  useEffect(() => {
    api<{ nodes: StudioNode[]; edges: StudioEdge[] }>("/v1/studio").then((data) => {
      setNodes(data.nodes);
      setEdges(data.edges);
    });
  }, []);

  const placed = useMemo(() => layoutNodes(nodes), [nodes]);
  const current = nodes.find((node) => node.id === selected);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="display text-4xl">Flow Studio</h1>
        <div className="flex gap-2">
          <button
            type="button"
            className={`rounded-full px-3 py-1 text-sm ${mode === "2d" ? "bg-copper text-white" : "border border-line"}`}
            onClick={() => setMode("2d")}
          >
            2D
          </button>
          <button
            type="button"
            className={`rounded-full px-3 py-1 text-sm ${mode === "3d" ? "bg-copper text-white" : "border border-line"}`}
            onClick={() => setMode("3d")}
          >
            3D
          </button>
        </div>
      </div>
      <div className="grid gap-4 lg:grid-cols-[1fr_280px]">
        <div
          className="h-[560px] overflow-hidden rounded-3xl border border-line bg-[#14120e]"
          onWheel={(event) => {
            if (mode !== "2d") return;
            event.preventDefault();
            setZoom((value) => Math.min(2.2, Math.max(0.5, value + (event.deltaY > 0 ? -0.08 : 0.08))));
          }}
        >
          {mode === "3d" ? (
            <FlowStage nodes={nodes} edges={edges} onSelect={setSelected} />
          ) : (
            <svg
              role="img"
              aria-label="Two-dimensional map of agents and flows"
              className="h-full w-full cursor-grab"
              onMouseDown={(event) => {
                const startX = event.clientX;
                const startY = event.clientY;
                const origin = { ...pan };
                function move(next: MouseEvent) {
                  setPan({ x: origin.x + next.clientX - startX, y: origin.y + next.clientY - startY });
                }
                function up() {
                  window.removeEventListener("mousemove", move);
                  window.removeEventListener("mouseup", up);
                }
                window.addEventListener("mousemove", move);
                window.addEventListener("mouseup", up);
              }}
            >
              <g transform={`translate(${pan.x} ${pan.y}) scale(${zoom})`}>
                {placed.map((node) => (
                  <g
                    key={node.id}
                    tabIndex={0}
                    transform={`translate(${160 + node.x * 36} ${180 + node.z * -28 + node.y * 40})`}
                    onClick={() => setSelected(node.id)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter") setSelected(node.id);
                    }}
                  >
                    <rect width="150" height="36" rx="12" fill={node.id === selected ? "#c4622d" : "#f4efe6"} />
                    <text x="12" y="23" fontSize="12" fill="#1c1915">
                      {node.label}
                    </text>
                  </g>
                ))}
              </g>
            </svg>
          )}
        </div>
        <aside className="rounded-3xl border border-line bg-[var(--card)] p-4">
          <p className="text-xs uppercase tracking-wide opacity-60">Selected</p>
          <h2 className="display text-2xl">{current?.label || "Choose a node"}</h2>
          <p className="mt-2 text-sm">{current?.detail}</p>
          <p className="mt-4 text-xs opacity-60">
            {current?.kind} · {current?.sector}
          </p>
          <p className="mt-4 text-xs opacity-60">Drag to orbit in 3D. Scroll to zoom the flat map. Pan the flat map by dragging.</p>
          <ul className="mt-4 max-h-48 space-y-1 overflow-auto">
            {nodes.map((node) => (
              <li key={node.id}>
                <button type="button" className="text-left text-xs underline" onClick={() => setSelected(node.id)}>
                  {node.label}
                </button>
              </li>
            ))}
          </ul>
        </aside>
      </div>
    </div>
  );
}
