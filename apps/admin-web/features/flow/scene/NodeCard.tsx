"use client";

import { SECTOR_COLORS } from "@/features/shared/sectors";
import { AlertTriangle, CheckCircle2, XCircle } from "lucide-react";
import { forwardRef, useSyncExternalStore } from "react";
import { iconFor } from "../icons";
import type { PulseStore } from "../pulse-store";
import type { FlowNode, NodeStatus } from "../types";

const STATUS_LABEL: Record<NodeStatus, string> = { ok: "healthy", attention: "needs attention", error: "error" };

function StatusMark({ status }: { status: NodeStatus }) {
  if (status === "error") return <XCircle size={15} className="shrink-0 text-danger" aria-hidden />;
  if (status === "attention") return <AlertTriangle size={15} className="shrink-0 text-warn" aria-hidden />;
  return <CheckCircle2 size={15} className="shrink-0 text-teal" aria-hidden />;
}

/** The DOM face of a node. It sits on the card plane in 3D and reads as a normal n8n card once the camera is top-down. */
type CardProps = { node: FlowNode; store: PulseStore; selected: boolean; onSelect: (id: string) => void };

/** drei's Html mounts its children in a separate React root, so everything arrives as props instead of context. */
export const NodeCard = forwardRef<HTMLButtonElement, CardProps>(function NodeCard({ node, store, selected, onSelect }, ref) {
  const status = useSyncExternalStore(
    store.subscribe,
    () => store.statusOf(node.id),
    () => "ok" as NodeStatus,
  );
  const Icon = iconFor(node.iconKey);
  const accent = SECTOR_COLORS[node.sector];

  return (
    <button
      ref={ref}
      type="button"
      className="flow-card"
      data-kind={node.kind}
      data-status={status}
      data-glow={node.kind === "agent" ? "teal" : "indigo"}
      data-selected={selected}
      data-node-id={node.id}
      aria-label={`${node.title}. ${node.subtitle}. Status ${STATUS_LABEL[status]}.`}
      aria-pressed={selected}
      style={{ ["--accent" as string]: accent }}
      onClick={() => onSelect(node.id)}
    >
      {node.kind === "agent" ? null : <span className="flow-port" style={{ left: -5 }} aria-hidden />}
      <span className="flow-icon">
        <Icon size={16} strokeWidth={2.2} aria-hidden />
      </span>
      <span className="flow-text">
        <span className="flow-title block">{node.shortTitle ?? node.title}</span>
        <span className="flow-sub block">{node.subtitle}</span>
      </span>
      <StatusMark status={status} />
      {node.kind === "agent" ? null : <span className="flow-port" style={{ right: -5 }} aria-hidden />}
    </button>
  );
});
