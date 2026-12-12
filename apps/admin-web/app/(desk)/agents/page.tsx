"use client";

import { PageHeader } from "@/components/page-header";
import { ErrorState } from "@/components/states";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { AgentDrawer } from "@/features/metrics/components/AgentDrawer";
import { AgentTable } from "@/features/metrics/components/AgentTable";
import { usePorts } from "@/lib/ports";
import { useResource } from "@/lib/use-resource";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";

function AgentsView() {
  const { metrics } = usePorts();
  const router = useRouter();
  const params = useSearchParams();
  const open = params.get("agent");
  const rows = useResource(() => metrics.getAgentMetrics(), "agents-page", 15_000);

  return (
    <>
      <PageHeader title="Agents" hint="Status, success, latency, and cost for every agent. Select a row for runs and logs." />
      <Card>
        {rows.status === "loading" ? <Skeleton className="h-72" /> : null}
        {rows.status === "error" ? <ErrorState what="Agents" onRetry={rows.reload} /> : null}
        {rows.status === "ready" ? (
          <AgentTable rows={rows.data} activeKey={open} onOpen={(key) => router.replace(`/agents?agent=${key}`)} />
        ) : null}
      </Card>
      <AgentDrawer agentKey={open} onClose={() => router.replace("/agents")} />
    </>
  );
}

export default function AgentsPage() {
  return (
    <Suspense fallback={<Skeleton className="h-72" />}>
      <AgentsView />
    </Suspense>
  );
}
