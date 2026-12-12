"use client";

import { EmptyState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { SECTOR_COLORS } from "@/features/shared/sectors";
import { relativeTime } from "@/features/shared/time";
import { usePorts } from "@/lib/ports";
import { useResource } from "@/lib/use-resource";
import { Activity, ArrowLeft, ArrowRight, Bot, ExternalLink, X } from "lucide-react";
import Link from "next/link";
import { useSyncExternalStore } from "react";
import { iconFor } from "../icons";
import type { PulseStore } from "../pulse-store";
import type { FlowGraph, NodeStatus } from "../types";
import { type Link as NodeLink, buildPanelView } from "../view-models";

const STATUS_TONE = { ok: "good", attention: "warn", error: "bad" } as const;
const STATUS_TEXT: Record<NodeStatus, string> = { ok: "Healthy", attention: "Needs attention", error: "Error" };

type Props = { graph: FlowGraph; nodeId: string; store: PulseStore; onClose: () => void; onSelect: (id: string) => void };

export function NodePanel({ graph, nodeId, store, onClose, onSelect }: Props) {
  const view = buildPanelView(graph, nodeId);
  const status = useSyncExternalStore(
    store.subscribe,
    () => store.statusOf(nodeId),
    () => "ok" as NodeStatus,
  );
  if (!view) return null;
  const Icon = iconFor(view.node.iconKey);

  return (
    <aside
      aria-label={`${view.node.title} details`}
      className="glass absolute inset-y-3 right-3 z-30 flex w-[340px] max-w-[calc(100%-1.5rem)] flex-col gap-4 overflow-y-auto rounded-2xl p-4 shadow-2xl"
    >
      <header className="flex items-start gap-3">
        <span
          className="grid h-10 w-10 shrink-0 place-items-center rounded-xl text-[#0a0f20]"
          style={{ background: SECTOR_COLORS[view.node.sector] }}
        >
          <Icon size={20} aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-base font-semibold">{view.node.title}</h2>
          <p className="text-xs text-muted">{view.node.subtitle}</p>
        </div>
        <Button variant="ghost" size="icon" className="h-8 w-8" aria-label="Close details" onClick={onClose}>
          <X size={15} />
        </Button>
      </header>
      <Badge tone={STATUS_TONE[status]} className="w-fit">
        {STATUS_TEXT[status]}
      </Badge>
      <p className="text-sm leading-relaxed text-ink/90">{view.node.description}</p>
      <dl className="grid grid-cols-2 gap-3 text-xs">
        <div>
          <dt className="text-muted">Owner agent</dt>
          <dd className="mt-0.5 flex items-center gap-1 font-medium">
            <Bot size={13} aria-hidden /> {view.ownerLabel}
          </dd>
        </div>
        <div>
          <dt className="text-muted">Sector</dt>
          <dd className="mt-0.5 font-medium">{view.node.sector}</dd>
        </div>
      </dl>
      <Links title="Inputs" icon="in" links={view.inputs} onSelect={onSelect} />
      <Links title="Outputs" icon="out" links={view.outputs} onSelect={onSelect} />
      <Activity_ nodeId={nodeId} logsHref={view.logsHref} />
    </aside>
  );
}

function Links({ title, icon, links, onSelect }: { title: string; icon: "in" | "out"; links: NodeLink[]; onSelect: (id: string) => void }) {
  const Arrow = icon === "in" ? ArrowLeft : ArrowRight;
  return (
    <section>
      <h3 className="mb-1.5 text-xs font-medium text-muted">{title}</h3>
      {links.length === 0 ? <p className="text-xs text-muted">None. This node starts or ends a path.</p> : null}
      <ul className="flex flex-wrap gap-1.5">
        {links.map((link) => (
          <li key={`${link.nodeId}-${link.label}`}>
            <button
              type="button"
              onClick={() => onSelect(link.nodeId)}
              className="flex items-center gap-1 rounded-xl border border-line bg-white/[0.03] px-2 py-1 text-xs transition-colors duration-200 hover:bg-white/[0.08]"
            >
              <Arrow size={11} aria-hidden /> {link.title}
              <span className="text-muted">· {link.label}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Activity_({ nodeId, logsHref }: { nodeId: string; logsHref: string }) {
  const { flow } = usePorts();
  const activity = useResource(() => flow.getNodeActivity(nodeId), nodeId);
  const now = Date.now();

  if (activity.status === "loading") return <Skeleton className="h-28" />;
  if (activity.status === "error") {
    return (
      <p role="alert" className="text-xs text-danger">
        Recent runs could not load.{" "}
        <button type="button" className="underline" onClick={activity.reload}>
          Try again
        </button>
      </p>
    );
  }
  const { recentRuns, errorCount, attentionCount } = activity.data;
  return (
    <section className="space-y-3">
      <div className="flex gap-2">
        <Badge tone={errorCount > 0 ? "bad" : "neutral"}>{errorCount} errors</Badge>
        <Badge tone={attentionCount > 0 ? "warn" : "neutral"}>{attentionCount} to review</Badge>
      </div>
      <h3 className="flex items-center gap-1.5 text-xs font-medium text-muted">
        <Activity size={12} aria-hidden /> Recent runs
      </h3>
      {recentRuns.length === 0 ? (
        <EmptyState title="No runs yet" hint="This node has not recorded activity for your company." />
      ) : (
        <ul className="space-y-2">
          {recentRuns.map((run) => (
            <li key={run.id} className="rounded-xl bg-white/[0.03] px-3 py-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <Badge tone={run.status === "ok" ? "good" : run.status === "error" ? "bad" : "warn"}>{run.status}</Badge>
                <span className="text-muted">{relativeTime(run.at, now)}</span>
              </div>
              <p className="mt-1">{run.summary}</p>
            </li>
          ))}
        </ul>
      )}
      <Button asChild variant="outline" size="sm" className="w-full">
        <Link href={logsHref}>
          <ExternalLink size={13} /> Open logs
        </Link>
      </Button>
    </section>
  );
}
