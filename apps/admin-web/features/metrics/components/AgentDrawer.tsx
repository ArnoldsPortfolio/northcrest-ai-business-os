"use client";

import { EmptyState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { nodeIdForAgentKey } from "@/features/flow/view-models";
import { relativeTime } from "@/features/shared/time";
import { usePorts } from "@/lib/ports";
import { useResource } from "@/lib/use-resource";
import Link from "next/link";
import type { AgentDetail } from "../types";
import { statusTone } from "../view-models";
import { Sparkline } from "./Sparkline";

export function AgentDrawer({ agentKey, onClose }: { agentKey: string | null; onClose: () => void }) {
  return (
    <Sheet open={agentKey !== null} onOpenChange={(open) => !open && onClose()}>
      {agentKey ? (
        <SheetContent title="Agent details">
          <DrawerBody agentKey={agentKey} />
        </SheetContent>
      ) : null}
    </Sheet>
  );
}

function DrawerBody({ agentKey }: { agentKey: string }) {
  const { metrics } = usePorts();
  const detail = useResource(() => metrics.getAgentDetail(agentKey), `agent-${agentKey}`);
  if (detail.status === "loading") return <Skeleton className="h-64" />;
  if (detail.status === "error")
    return (
      <p role="alert" className="text-sm text-danger">
        This agent could not load.{" "}
        <button type="button" className="underline" onClick={detail.reload}>
          Try again
        </button>
      </p>
    );
  if (!detail.data) return <EmptyState title="Agent not found" hint="It may belong to another company or have been retired." />;
  return <DetailView detail={detail.data} />;
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl bg-white/[0.04] px-3 py-2">
      <dt className="text-[11px] text-muted">{label}</dt>
      <dd className="text-sm font-semibold tabular-nums">{value}</dd>
    </div>
  );
}

function DetailView({ detail }: { detail: AgentDetail }) {
  const { metric, recentRuns, trend } = detail;
  const now = Date.now();
  return (
    <div className="space-y-5">
      <div>
        <h3 className="text-xl font-semibold">{metric.displayName}</h3>
        <div className="mt-1 flex items-center gap-2 text-xs text-muted">
          {metric.sector} <Badge tone={statusTone(metric.status)}>{metric.status}</Badge>
        </div>
      </div>
      <dl className="grid grid-cols-2 gap-2">
        <Stat label="Tasks run" value={metric.tasksRun.toLocaleString("en-US")} />
        <Stat label="Success rate" value={`${metric.successRate}%`} />
        <Stat label="Error rate" value={`${metric.errorRate}%`} />
        <Stat label="Latency" value={`${metric.latencyMs} ms`} />
        <Stat label="Cost" value={`$${metric.costUsd.toFixed(2)}`} />
        <Stat label="Tokens" value={metric.tokens.toLocaleString("en-US")} />
        <Stat label="Handoffs" value={String(metric.handoffs)} />
        <Stat label="Escalations" value={String(metric.escalations)} />
      </dl>
      {trend.length > 1 ? (
        <div>
          <p className="mb-1 text-xs text-muted">Tasks per hour, last 24h</p>
          <Sparkline values={trend} height={56} />
        </div>
      ) : null}
      <div>
        <h4 className="mb-2 text-xs font-medium text-muted">Recent runs</h4>
        {recentRuns.length === 0 ? (
          <EmptyState title="No recent runs" hint="This agent has not recorded activity yet." />
        ) : (
          <ul className="space-y-2">
            {recentRuns.map((run) => (
              <li key={run.id} className="rounded-xl bg-white/[0.04] px-3 py-2 text-xs">
                <div className="flex items-center justify-between">
                  <Badge tone={run.status === "ok" ? "good" : run.status === "error" ? "bad" : "warn"}>{run.status}</Badge>
                  <span className="text-muted">{relativeTime(run.at, now)}</span>
                </div>
                <p className="mt-1">{run.summary}</p>
              </li>
            ))}
          </ul>
        )}
      </div>
      <Button asChild variant="outline" size="sm" className="w-full">
        <Link href={`/studio?node=${nodeIdForAgentKey(metric.agentKey)}`}>Show in Flow Studio</Link>
      </Button>
    </div>
  );
}
