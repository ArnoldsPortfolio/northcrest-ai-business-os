"use client";

import { PageHeader } from "@/components/page-header";
import { EmptyState, ErrorState } from "@/components/states";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { EngineerFeed } from "@/features/fleet/components/EngineerFeed";
import { summarizeEngineers } from "@/features/fleet/view-models";
import { SECTOR_COLORS } from "@/features/shared/sectors";
import { relativeTime } from "@/features/shared/time";
import { usePorts } from "@/lib/ports";
import { useResource } from "@/lib/use-resource";

export default function EngineersPage() {
  const { fleet } = usePorts();
  const updates = useResource(() => fleet.getUpdates(), "engineers", 15_000);

  if (updates.status === "loading") return <Skeleton className="h-96" />;
  if (updates.status === "error") return <ErrorState what="Engineers" onRetry={updates.reload} />;
  const people = summarizeEngineers(updates.data);
  const now = Date.now();
  return (
    <>
      <PageHeader title="Engineers" hint="People on your team who changed settings or ran something by hand." />
      <div className="grid gap-4 xl:grid-cols-[1fr_1.2fr]">
        <Card>
          <h2 className="mb-3 text-sm font-semibold">Team</h2>
          {people.length === 0 ? (
            <EmptyState title="No engineer activity" hint="When someone edits settings or runs a simulation, they appear here." />
          ) : (
            <ul className="space-y-2">
              {people.map((person) => (
                <li key={person.name} className="rounded-xl bg-white/[0.03] px-3 py-2.5">
                  <div className="flex items-center justify-between text-sm">
                    <span className="font-medium">{person.name}</span>
                    <span className="text-xs text-muted">
                      {person.updateCount} update{person.updateCount === 1 ? "" : "s"} · {relativeTime(person.lastAt, now)}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-muted">{person.lastSummary}</p>
                  <div className="mt-2 flex gap-1.5">
                    {person.sectors.map((sector) => (
                      <span
                        key={sector}
                        className="rounded-full px-2 py-0.5 text-[10px]"
                        style={{ background: `${SECTOR_COLORS[sector]}22`, color: SECTOR_COLORS[sector] }}
                      >
                        {sector}
                      </span>
                    ))}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <EngineerFeed updates={updates.data} limit={12} />
      </div>
    </>
  );
}
