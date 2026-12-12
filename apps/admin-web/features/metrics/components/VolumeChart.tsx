"use client";

import { EmptyState, ErrorState } from "@/components/states";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { usePorts } from "@/lib/ports";
import { useResource } from "@/lib/use-resource";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { VolumeRange } from "../types";
import { volumeTotals } from "../view-models";

const RANGES: { value: VolumeRange; label: string }[] = [
  { value: "24h", label: "24 hours" },
  { value: "7d", label: "7 days" },
  { value: "30d", label: "30 days" },
];

export function VolumeChart() {
  const { metrics } = usePorts();
  const [range, setRange] = useState<VolumeRange>("24h");
  const volume = useResource(() => metrics.getTaskVolume(range), `volume-${range}`, 30_000);
  const totals = volume.data ? volumeTotals(volume.data) : null;

  return (
    <Card className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold">Task volume</h2>
          <p className="text-xs text-muted">
            {totals
              ? `${totals.completed.toLocaleString("en-US")} completed · ${totals.failed.toLocaleString("en-US")} failed (${totals.failureRate}%)`
              : "Completed and failed tasks"}
          </p>
        </div>
        <Tabs value={range} onValueChange={(value) => setRange(value as VolumeRange)}>
          <TabsList aria-label="Time range">
            {RANGES.map((item) => (
              <TabsTrigger key={item.value} value={item.value}>
                {item.label}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
      </div>
      <div className="h-[240px]" role="img" aria-label={`Task volume over ${range}`}>
        <ChartBody volume={volume} />
      </div>
    </Card>
  );
}

function ChartBody({ volume }: { volume: ReturnType<typeof useResource<import("../types").VolumePoint[]>> }) {
  if (volume.status === "loading") return <Skeleton className="h-full" />;
  if (volume.status === "error") return <ErrorState what="Task volume" onRetry={volume.reload} />;
  const empty = volume.data.every((point) => point.completed + point.failed === 0);
  if (empty) return <EmptyState title="No tasks in this range" hint="Activity appears here as agents run work for your company." />;
  return (
    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
      <BarChart data={volume.data} margin={{ top: 8, right: 4, bottom: 0, left: -18 }}>
        <CartesianGrid stroke="var(--line)" vertical={false} />
        <XAxis
          dataKey="label"
          tickLine={false}
          axisLine={false}
          tick={{ fill: "rgb(var(--muted))", fontSize: 11 }}
          interval="preserveStartEnd"
          minTickGap={18}
        />
        <YAxis tickLine={false} axisLine={false} tick={{ fill: "rgb(var(--muted))", fontSize: 11 }} />
        <Tooltip
          cursor={{ fill: "var(--line)" }}
          contentStyle={{ background: "var(--card)", border: "1px solid var(--line)", borderRadius: 12, fontSize: 12 }}
        />
        <Bar dataKey="completed" name="Completed" stackId="a" fill="rgb(var(--fg))" radius={[0, 0, 0, 0]} isAnimationActive={false} />
        <Bar dataKey="failed" name="Failed" stackId="a" fill="rgb(var(--muted))" radius={[4, 4, 0, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}
