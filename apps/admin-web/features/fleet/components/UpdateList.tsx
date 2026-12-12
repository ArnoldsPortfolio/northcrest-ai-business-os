import { EmptyState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { relativeTime } from "@/features/shared/time";
import { Bot, Wrench } from "lucide-react";
import type { FleetUpdate } from "../types";

const TONE = { ok: "good", attention: "warn", error: "bad" } as const;

export function UpdateList({ updates, empty }: { updates: FleetUpdate[]; empty: string }) {
  if (updates.length === 0) return <EmptyState title="No updates yet" hint={empty} />;
  const now = Date.now();
  return (
    <ul className="space-y-2">
      {updates.map((update) => {
        const Icon = update.actorKind === "engineer" ? Wrench : Bot;
        return (
          <li
            key={update.id}
            className="flex gap-3 rounded-xl bg-white/[0.03] px-3 py-2.5 text-sm transition-colors duration-200 hover:bg-white/[0.06]"
          >
            <Icon size={15} className="mt-0.5 shrink-0 text-indigo" aria-hidden />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-x-2 text-xs">
                <span className="font-medium">{update.actorName}</span>
                <span className="text-muted">{update.actorKind}</span>
                <Badge tone={TONE[update.status]}>{update.status}</Badge>
                <span className="ml-auto text-muted">{relativeTime(update.createdAt, now)}</span>
              </div>
              <p className="mt-1 break-words">{update.summary}</p>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
