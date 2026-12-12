import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import type { Kpi } from "../types";
import { toKpiView } from "../view-models";
import { Sparkline } from "./Sparkline";

export function KpiCard({ kpi }: { kpi: Kpi }) {
  const view = toKpiView(kpi);
  return (
    <Card className="flex flex-col gap-2 raised-hover hover:border-ink/30">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs text-muted">{view.label}</p>
        {view.deltaLabel ? <Badge tone={view.tone === "neutral" ? "neutral" : view.tone}>{view.deltaLabel}</Badge> : null}
      </div>
      <p className="text-3xl font-semibold tracking-tight tabular-nums">{view.display}</p>
      {view.hasSeries ? <Sparkline values={kpi.series} /> : <div className="h-9 text-[11px] text-muted/70">No history yet</div>}
    </Card>
  );
}
