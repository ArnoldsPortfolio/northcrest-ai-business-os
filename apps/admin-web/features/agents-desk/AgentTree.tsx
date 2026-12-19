"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import { orbForAgentKey } from "@/components/agent-orb/orb";
import { cn } from "@/lib/utils";
import type { AgentRow } from "./tree";

export function AgentTree({
  rows,
  agentKey,
  expanded,
  onSelect,
  onToggle,
}: {
  rows: AgentRow[];
  agentKey: string;
  expanded: ReadonlySet<string>;
  onSelect: (key: string) => void;
  onToggle: (key: string) => void;
}) {
  return (
    <nav aria-label="Agents" className="flex max-h-80 flex-col gap-1 overflow-y-auto lg:max-h-[640px]">
      {rows.map((row) => (
        <AgentTreeRow
          key={row.key}
          row={row}
          selected={row.key === agentKey}
          open={row.folder && expanded.has(row.key)}
          onSelect={onSelect}
          onToggle={onToggle}
        />
      ))}
    </nav>
  );
}

function AgentTreeRow({
  row,
  selected,
  open,
  onSelect,
  onToggle,
}: {
  row: AgentRow;
  selected: boolean;
  open: boolean;
  onSelect: (key: string) => void;
  onToggle: (key: string) => void;
}) {
  return (
    <div className={cn(row.depth === 1 ? "ml-3 border-l border-line pl-2" : "")}>
      <button
        type="button"
        data-agent-key={row.key}
        data-depth={row.depth}
        aria-current={selected ? "page" : undefined}
        aria-expanded={row.folder ? open : undefined}
        onClick={() => choose(row, onSelect, onToggle)}
        className={cn(
          "flex w-full items-center gap-2 rounded-xl border border-line px-3 py-2 text-left text-sm",
          selected ? "bg-accent text-white" : "bg-paper text-ink",
          row.enabled ? "" : "opacity-60",
        )}
      >
        <FolderMark folder={row.folder} open={open} depth={row.depth} agentKey={row.key} />
        <span className="min-w-0">
          <span className="block truncate font-medium">{row.name}</span>
          <span className="block text-[11px] opacity-80">{row.enabled ? "Chat" : "Off in Settings"}</span>
        </span>
      </button>
    </div>
  );
}

function choose(row: AgentRow, onSelect: (key: string) => void, onToggle: (key: string) => void) {
  onSelect(row.key);
  if (!row.folder) return;
  onToggle(row.key);
}

function FolderMark({ folder, open, depth, agentKey }: { folder: boolean; open: boolean; depth: number; agentKey: string }) {
  const orb = orbForAgentKey(agentKey);
  if (folder) {
    return (
      <span aria-hidden className="w-3 shrink-0 text-center text-xs">
        {open ? "▾" : "▸"}
      </span>
    );
  }
  if (orb) return <AgentOrb agent={orb} state="idle" size={24} decorative />;
  if (depth === 0) return <span className="w-3 shrink-0" />;
  return <span className="w-3 shrink-0 text-center text-[10px] opacity-70">–</span>;
}
