import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import type { Kpi } from "../types";
import { toKpiView } from "../view-models";
import { Sparkline } from "./Sparkline";

const kpiValueSize = "clamp(0.95rem, 20cqi, 1.875rem)";

export function KpiCard({ kpi }: { kpi: Kpi }) {
  const view = toKpiView(kpi);
  return (
    <Card className="flex min-w-0 flex-col gap-2 p-3 raised-hover hover:border-ink/30 xl:p-4" style={{ containerType: "inline-size" }}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-muted">{view.label}</p>
        {view.deltaLabel ? <Badge tone={view.tone === "neutral" ? "neutral" : view.tone}>{view.deltaLabel}</Badge> : null}
      </div>
      <p className="whitespace-nowrap font-semibold leading-none tracking-tight tabular-nums" style={{ fontSize: kpiValueSize }}>
        {view.display}
      </p>
      {view.hasSeries ? <Sparkline values={kpi.series} /> : <div className="h-9 text-[11px] text-muted/70">No history yet</div>}
    </Card>
  );
}
