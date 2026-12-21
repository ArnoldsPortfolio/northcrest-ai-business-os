"use client";

import { PageHeader } from "@/components/page-header";
import { ErrorState } from "@/components/states";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { AgentsDesk } from "@/features/agents-desk/AgentsDesk";
import { chatHref, hiddenChat } from "@/features/agents-hub/chips";
import { canUseAssistant } from "@/features/assistant/access";
import { AgentDrawer } from "@/features/metrics/components/AgentDrawer";
import { AgentTable } from "@/features/metrics/components/AgentTable";
import { useSession } from "@/features/shell/session-context";
import { usePorts } from "@/lib/ports";
import { useResource } from "@/lib/use-resource";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect } from "react";

const CATALOG_KEYS = new Set([
  "personal-assistant",
  "customer-service",
  "cs-follow-up",
  "cs-reviews",
  "marketing",
  "mkt-content",
  "mkt-ads",
  "mkt-social",
  "sales",
  "sales-lead-follow-up",
  "sales-quotes",
  "sales-pipeline",
  "operations",
  "ops-scheduling",
  "ops-job-tracking",
  "ops-inventory",
  "finance",
  "fin-invoicing",
  "fin-collections",
  "fin-expenses",
]);

function AgentsView() {
  const params = useSearchParams();
  const router = useRouter();
  const { session } = useSession();
  const query = params.get("agent");
  const hubKeys = new Set(["personal-assistant", "sales-lead-follow-up"]);
  const retired = Boolean(query && hiddenChat(query));
  const deskKey = query && CATALOG_KEYS.has(query) && !hubKeys.has(query) ? query : null;
  const goesHome = canUseAssistant(session.role) && (!query || retired);
  useEffect(() => {
    if (!canUseAssistant(session.role)) return;
    if (!query || hiddenChat(query)) {
      router.replace("/");
      return;
    }
    if (CATALOG_KEYS.has(query)) router.replace(chatHref(query));
  }, [query, router, session.role]);
  if (goesHome) return <Skeleton className="h-72" />;
  return (
    <div className="space-y-8">
      {canUseAssistant(session.role) && deskKey ? <AgentsDesk agentKey={deskKey} /> : null}
      {canUseAssistant(session.role) ? null : <JourneyMetrics />}
    </div>
  );
}

function JourneyMetrics() {
  const { metrics } = usePorts();
  const router = useRouter();
  const params = useSearchParams();
  const open = params.get("agent");
  const rows = useResource(() => metrics.getAgentMetrics(), "agents-page", 15_000);
  return (
    <>
      <PageHeader title="Agents" hint="Status, success, latency, and cost for every journey agent. Select a row for runs and logs." />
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
