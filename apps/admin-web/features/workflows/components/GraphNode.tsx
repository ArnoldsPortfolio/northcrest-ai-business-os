"use client";

import { cn } from "@/lib/utils";
import { Handle, type Node, type NodeProps, Position } from "@xyflow/react";
import { AlertTriangle, Check, GitBranch, Zap } from "lucide-react";
import { useEffect, useState } from "react";
import { frameClass, motionClass, visualFor } from "../monitor/status";

export type GraphNodeData = {
  title: string;
  subtitle: string;
  kind: string;
  issue: string;
  live?: string;
  showAdd: boolean;
  onAdd?: (id: string) => void;
};

type GraphNodeType = Node<GraphNodeData, "graph">;

export function GraphNode({ id, data, selected }: NodeProps<GraphNodeType>) {
  const trigger = data.kind === "start";
  const reduced = useReducedMotion();
  const visual = visualFor(data.live);
  return (
    <div className="relative w-[168px]">
      {trigger ? <Zap className="absolute -left-5 top-8 text-amber-200" size={16} aria-hidden /> : null}
      <Handle type="target" position={Position.Left} className="!-left-1 !h-3 !w-3 !border-0 !bg-[#d4d4d4]" />
      <div
        className={cn(
          "grid h-[88px] w-[88px] place-items-center border bg-[#2a2a2a] text-white",
          trigger ? "rounded-l-[28px] rounded-r-2xl" : "rounded-2xl",
          data.issue ? "border-red-500" : selected ? "border-white" : "border-white/25",
          frameClass(visual),
          motionClass(visual, reduced),
        )}
      >
        <GitBranch size={28} aria-hidden />
        {visual === "done" ? (
          <span className="absolute -right-1 -top-1 grid h-5 w-5 place-items-center rounded-full bg-[#f5f5f5] text-black">
            <Check size={12} aria-label="Completed" />
          </span>
        ) : null}
        {data.issue ? (
          <span className="absolute -right-1 -top-1 grid h-5 w-5 place-items-center rounded-full bg-red-600 text-white" title={data.issue}>
            <AlertTriangle size={12} aria-label="Problem" />
          </span>
        ) : null}
      </div>
      <Handle type="source" position={Position.Right} className="!-right-1 !h-3.5 !w-3.5 !border-2 !border-[#111] !bg-white" />
      {data.showAdd ? (
        <button
          type="button"
          aria-label={`Add a step after ${data.title}`}
          onClick={() => data.onAdd?.(id)}
          className="nodrag nopan absolute -right-9 top-8 grid h-6 w-6 place-items-center rounded-full border border-white/30 bg-[#1b1b1b] text-sm"
        >
          +
        </button>
      ) : null}
      <p className="mt-2 whitespace-normal break-words text-center text-[12px] leading-snug text-white">{data.title}</p>
      <p className="whitespace-normal break-words text-center text-[11px] leading-snug text-white/60">{data.subtitle}</p>
    </div>
  );
}

function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReduced(media.matches);
    const onChange = () => setReduced(media.matches);
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, []);
  return reduced;
}
