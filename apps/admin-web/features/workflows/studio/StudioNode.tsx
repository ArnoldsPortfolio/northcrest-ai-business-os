"use client";

import type { Node, NodeProps } from "@xyflow/react";
import { GitBranch } from "lucide-react";
import { NodeHandles } from "./NodeHandles";
import { PILL_LABEL, type PillStatus } from "./status";

export type StudioData = {
  nodeKey: string;
  label: string;
  config: Record<string, string | number | boolean>;
  sector: string;
  accent: string;
  subtitle: string;
  status: PillStatus;
  live: boolean;
};

export type StudioNodeType = Node<StudioData, "studio">;

const PILL_COLOR: Record<PillStatus, string> = {
  running: "#34d399",
  waiting: "#fbbf24",
  error: "#f87171",
  idle: "#a1a1aa",
};

export function StudioNode({ data, selected, isConnectable }: NodeProps<StudioNodeType>) {
  const status = data.status ?? "idle";
  return (
    <button
      type="button"
      className={data.live && status === "running" ? "flow-live relative" : "relative"}
      aria-pressed={selected}
      style={{ ["--accent" as string]: data.accent }}
    >
      <NodeHandles connectable={isConnectable} />
      <span
        className="flex min-w-44 items-center gap-2 rounded-2xl border bg-[var(--card)] px-3 py-2 text-left text-ink shadow-sm"
        style={{ borderColor: data.accent }}
      >
        <span className="grid h-8 w-8 place-items-center rounded-xl" style={{ background: data.accent, color: "#0a0a0a" }}>
          <GitBranch size={16} aria-hidden />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-medium">{data.label}</span>
          <span className="block truncate text-[10px] uppercase tracking-wide text-muted">{data.subtitle}</span>
        </span>
        <span
          className="rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase"
          style={{ color: PILL_COLOR[status], border: `1px solid ${PILL_COLOR[status]}` }}
        >
          {PILL_LABEL[status]}
        </span>
      </span>
    </button>
  );
}
