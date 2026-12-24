"use client";

import { PageHeader } from "@/components/page-header";
import { ErrorState } from "@/components/states";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { CustomizeGrid, EditToggle, useDashboardLayout } from "@/features/dashboard-layout/CustomizeGrid";
import { DEFAULT_LAYOUT } from "@/features/dashboard-layout/layout";
import { EngineerFeed } from "@/features/fleet/components/EngineerFeed";
import { FleetTabs } from "@/features/fleet/components/FleetTabs";
import { AgentDrawer } from "@/features/metrics/components/AgentDrawer";
import { AgentTable } from "@/features/metrics/components/AgentTable";
import { KpiCard } from "@/features/metrics/components/KpiCard";
import { VolumeChart } from "@/features/metrics/components/VolumeChart";
import { GetStarted } from "@/features/setup/GetStarted";
import { usePorts } from "@/lib/ports";
import { useResource } from "@/lib/use-resource";
import { useState } from "react";

const REFRESH_MS = 15_000;
const KPI_GRID = "grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6";
const FLEET_GRID = "grid gap-4 md:grid-cols-2 xl:grid-cols-[1.4fr_1fr]";

function KpiRow() {
  const { metrics } = usePorts();
  const kpis = useResource(() => metrics.getKpis(), "kpis", REFRESH_MS);
  if (kpis.status === "loading") {
    return (
      <div className={KPI_GRID}>
        {["a", "b", "c", "d", "e", "f"].map((id) => (
          <Skeleton key={id} className="h-[128px]" />
        ))}
      </div>
    );
  }
  if (kpis.status === "error") return <ErrorState what="Key numbers" onRetry={kpis.reload} />;
  return (
    <div className={KPI_GRID}>
      {kpis.data.map((kpi) => (
        <KpiCard key={kpi.id} kpi={kpi} />
      ))}
    </div>
  );
}

function AgentSection({ onOpen }: { onOpen: (key: string) => void }) {
  const { metrics } = usePorts();
  const rows = useResource(() => metrics.getAgentMetrics(), "agents", REFRESH_MS);
  return (
    <Card>
      <h2 className="mb-2 text-sm font-semibold">Agents</h2>
      {rows.status === "loading" ? <Skeleton className="h-64" /> : null}
      {rows.status === "error" ? <ErrorState what="Agent metrics" onRetry={rows.reload} /> : null}
      {rows.status === "ready" ? <AgentTable rows={rows.data} onOpen={onOpen} /> : null}
    </Card>
  );
}

function FleetSection() {
  const { fleet } = usePorts();
  const updates = useResource(() => fleet.getUpdates(), "fleet", REFRESH_MS);
  if (updates.status === "loading") {
    return (
      <div className={FLEET_GRID}>
        <Skeleton className="h-80" />
        <Skeleton className="h-80" />
      </div>
    );
  }
  if (updates.status === "error") return <ErrorState what="Fleet updates" onRetry={updates.reload} />;
  return (
    <div className={FLEET_GRID}>
      <FleetTabs updates={updates.data} />
      <EngineerFeed updates={updates.data} />
    </div>
  );
}

export default function CommandCenterPage() {
  const [openAgent, setOpenAgent] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const { layout, update } = useDashboardLayout();
  return (
    <div className="space-y-4">
      <PageHeader
        title="Command Center"
        hint="Everything your agents and engineers did, at a glance."
        actions={<EditToggle editing={editing} onToggle={() => setEditing(!editing)} onReset={() => update(DEFAULT_LAYOUT)} />}
      />
      <GetStarted />
      <CustomizeGrid
        editing={editing}
        layout={layout}
        update={update}
        widgets={{
          kpis: <KpiRow />,
          volume: <VolumeChart />,
          agents: <AgentSection onOpen={setOpenAgent} />,
          fleet: <FleetSection />,
        }}
      />
      <AgentDrawer agentKey={openAgent} onClose={() => setOpenAgent(null)} />
    </div>
  );
}
