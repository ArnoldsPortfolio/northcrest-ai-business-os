"use client";

import { ownerTitle } from "../plain-labels";
import { sectorColor } from "../studio/sectors";
import { type PaletteItem, groupBySector } from "../view-model";

function ModuleMark({
  id,
  on,
  canToggle,
  onToggle,
}: {
  id: string;
  on: boolean;
  canToggle: boolean;
  onToggle?: (nodeKey: string, next: boolean) => void;
}) {
  if (!canToggle) {
    return <p className="px-2 text-[10px] uppercase tracking-[0.14em] text-muted">{on ? "On" : "Unavailable"}</p>;
  }
  return (
    <button
      type="button"
      aria-pressed={on}
      aria-label={`${on ? "Turn off" : "Turn on"} ${id}`}
      onClick={() => onToggle?.(id, !on)}
      className="mx-2 mb-1 rounded-full border border-line px-2 py-0.5 text-[10px] uppercase tracking-[0.14em]"
    >
      {on ? "On" : "Off"}
    </button>
  );
}

export function WorkflowPicker({
  items,
  selected,
  onSelect,
  enabled,
  canToggle,
  onToggle,
  technical = false,
}: {
  items: PaletteItem[];
  selected: string;
  onSelect: (nodeKey: string) => void;
  enabled?: Record<string, boolean>;
  canToggle?: boolean;
  onToggle?: (nodeKey: string, next: boolean) => void;
  technical?: boolean;
}) {
  const groups = groupBySector(items);
  return (
    <aside className="rounded-3xl border border-line bg-[var(--card)] p-3">
      <h2 className="mb-2 text-xs font-semibold uppercase tracking-[0.16em] text-muted">Workflows</h2>
      <div className="max-h-[640px] space-y-3 overflow-auto">
        {groups.map((group) => (
          <section key={group.sector}>
            <h3 className="px-1 text-[10px] font-semibold uppercase tracking-[0.16em]" style={{ color: sectorColor(group.sector) }}>
              {group.sector}
            </h3>
            <ul className="mt-1 space-y-1 border-l-2 pl-2" style={{ borderColor: sectorColor(group.sector) }}>
              {group.items.map((item) => {
                const active = item.id === selected;
                const on = item.id === "F1" || enabled?.[item.id] === true;
                const known = item.id === "F1" || enabled?.[item.id] !== undefined;
                return (
                  <li key={item.id} className={known && !on ? "opacity-50" : undefined}>
                    <button
                      type="button"
                      aria-current={active ? "true" : undefined}
                      onClick={() => onSelect(item.id)}
                      className={`w-full rounded-xl border px-2 py-1.5 text-left text-sm ${active ? "border-ink bg-ink/10" : "border-transparent hover:border-line"}`}
                    >
                      {technical ? <span className="block text-[10px] uppercase tracking-[0.14em] text-muted">{item.id}</span> : null}
                      <span className="block whitespace-normal break-words">{ownerTitle(item.name, technical)}</span>
                    </button>
                    {known ? (
                      <ModuleMark id={item.id} on={on} canToggle={Boolean(canToggle) && item.id !== "F1"} onToggle={onToggle} />
                    ) : null}
                  </li>
                );
              })}
            </ul>
          </section>
        ))}
      </div>
    </aside>
  );
}
