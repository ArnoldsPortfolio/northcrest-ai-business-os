"use client";

import { PageHeader } from "@/components/page-header";
import { ErrorState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { UpdateList } from "@/features/fleet/components/UpdateList";
import { groupBySector } from "@/features/fleet/view-models";
import { SECTORS, SECTOR_COLORS } from "@/features/shared/sectors";
import { usePorts } from "@/lib/ports";
import { useResource } from "@/lib/use-resource";
import { Cable, TriangleAlert } from "lucide-react";

export default function FleetsPage() {
  const { fleet, metrics } = usePorts();
  const updates = useResource(() => fleet.getUpdates(), "fleets-updates", 15_000);
  const agents = useResource(() => metrics.getAgentMetrics(), "fleets-agents", 15_000);

  if (updates.status === "error" || agents.status === "error") {
    return (
      <ErrorState
        what="Fleets"
        onRetry={() => {
          updates.reload();
          agents.reload();
        }}
      />
    );
  }
  if (updates.status === "loading" || agents.status === "loading") {
    return (
      <div className="grid gap-4 lg:grid-cols-2">
        {SECTORS.map((sector) => (
          <Skeleton key={sector} className="h-64" />
        ))}
      </div>
    );
  }
  const groups = groupBySector(updates.data);
  return (
    <>
      <PageHeader title="Fleets" hint="One fleet per sector, with its agents and latest updates." />
      <div className="grid gap-4 lg:grid-cols-2">
        {groups.map((group) => {
          const members = agents.data.filter((agent) => agent.sector === group.sector);
          return (
            <Card key={group.sector} className="flex flex-col gap-3">
              <div className="flex items-center justify-between">
                <h2 className="flex items-center gap-2 text-sm font-semibold">
                  <span className="h-2.5 w-2.5 rounded-full" style={{ background: SECTOR_COLORS[group.sector] }} aria-hidden />
                  {group.sector}
                </h2>
                <Badge tone={group.needsAttention ? "warn" : "good"}>
                  {group.needsAttention ? <TriangleAlert size={11} aria-hidden /> : <Cable size={11} aria-hidden />}
                  {group.needsAttention ? "Needs a look" : "Quiet"}
                </Badge>
              </div>
              <p className="text-xs text-muted">
                {members.length === 0 ? "No agents in this fleet yet." : members.map((member) => member.displayName).join(" · ")}
              </p>
              <UpdateList updates={group.updates.slice(0, 4)} empty={`${group.sector} has not reported yet.`} />
            </Card>
          );
        })}
      </div>
    </>
  );
}
