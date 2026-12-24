"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import { orbForAgentKey } from "@/components/agent-orb/orb";
import { EmptyState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { relativeTime } from "@/features/shared/time";
import { cn } from "@/lib/utils";
import { ArrowDown, ArrowUp, ChevronsUpDown } from "lucide-react";
import { useMemo, useState } from "react";
import type { AgentMetric } from "../types";
import { type AgentSortKey, type SortDirection, nextSort, sortAgents, statusTone } from "../view-models";

const COLUMNS: { key: AgentSortKey; label: string; numeric?: boolean }[] = [
  { key: "displayName", label: "Agent" },
  { key: "sector", label: "Sector" },
  { key: "status", label: "Status" },
  { key: "tasksRun", label: "Tasks", numeric: true },
  { key: "successRate", label: "Success", numeric: true },
  { key: "latencyMs", label: "Latency", numeric: true },
  { key: "costUsd", label: "Cost", numeric: true },
  { key: "lastActivityAt", label: "Last active" },
];

type Props = { rows: AgentMetric[]; onOpen: (agentKey: string) => void; activeKey?: string | null };

export function AgentTable({ rows, onOpen, activeKey }: Props) {
  const [sort, setSort] = useState<{ key: AgentSortKey; direction: SortDirection }>({ key: "tasksRun", direction: "desc" });
  const sorted = useMemo(() => sortAgents(rows, sort.key, sort.direction), [rows, sort]);
  if (rows.length === 0) return <EmptyState title="No agents yet" hint="Agents appear here once your company is onboarded." />;
  const now = Date.now();

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[720px] text-sm">
        <thead>
          <tr className="text-left text-xs text-muted">
            {COLUMNS.map((column) => (
              <th
                key={column.key}
                scope="col"
                aria-sort={ariaSort(sort, column.key)}
                className={cn("px-3 py-2 font-medium", column.numeric && "text-right")}
              >
                <button
                  type="button"
                  onClick={() => setSort((current) => nextSort(current, column.key))}
                  className="inline-flex min-h-11 items-center gap-1 rounded-lg hover:text-ink xl:min-h-0"
                >
                  {column.label}
                  <SortIcon active={sort.key === column.key} direction={sort.direction} />
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sorted.map((row) => (
            // biome-ignore lint/a11y/useKeyWithClickEvents: the agent name button in the first cell is the keyboard path
            <tr
              key={row.agentKey}
              className={cn(
                "cursor-pointer border-t border-line transition-colors duration-200 hover:bg-ink/[0.04]",
                activeKey === row.agentKey && "bg-ink/10",
              )}
              onClick={() => onOpen(row.agentKey)}
            >
              <td className="px-3 py-2.5 font-medium">
                <button
                  type="button"
                  onClick={() => onOpen(row.agentKey)}
                  className="min-h-10 rounded-lg text-left hover:text-ink"
                  aria-label={`Open details for ${row.displayName}`}
                >
                  <span className="inline-flex items-center gap-2">
                    <RowOrb agentKey={row.agentKey} />
                    {row.displayName}
                  </span>
                </button>
              </td>
              <td className="px-3 py-2.5 text-muted">{row.sector}</td>
              <td className="px-3 py-2.5">
                <Badge tone={statusTone(row.status)}>{row.status}</Badge>
              </td>
              <td className="px-3 py-2.5 text-right tabular-nums">{row.tasksRun.toLocaleString("en-US")}</td>
              <td className="px-3 py-2.5 text-right tabular-nums">{row.successRate}%</td>
              <td className="px-3 py-2.5 text-right tabular-nums">{row.latencyMs} ms</td>
              <td className="px-3 py-2.5 text-right tabular-nums">${row.costUsd.toFixed(2)}</td>
              <td className="px-3 py-2.5 text-muted">{relativeTime(row.lastActivityAt, now)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RowOrb({ agentKey }: { agentKey: string }) {
  const orb = orbForAgentKey(agentKey);
  if (!orb) return null;
  return <AgentOrb agent={orb} state="idle" size={24} decorative />;
}

function ariaSort(sort: { key: AgentSortKey; direction: SortDirection }, key: AgentSortKey): "ascending" | "descending" | "none" {
  if (sort.key !== key) return "none";
  return sort.direction === "asc" ? "ascending" : "descending";
}

function SortIcon({ active, direction }: { active: boolean; direction: SortDirection }) {
  if (!active) return <ChevronsUpDown size={12} className="opacity-50" aria-hidden />;
  return direction === "asc" ? <ArrowUp size={12} aria-hidden /> : <ArrowDown size={12} aria-hidden />;
}
