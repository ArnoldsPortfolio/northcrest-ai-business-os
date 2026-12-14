"use client";

import { sectorColor } from "../studio/sectors";
import { type PaletteItem, groupBySector } from "../view-model";

export function WorkflowPicker({
  items,
  selected,
  onSelect,
}: {
  items: PaletteItem[];
  selected: string;
  onSelect: (nodeKey: string) => void;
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
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      aria-current={active ? "true" : undefined}
                      onClick={() => onSelect(item.id)}
                      className={`w-full rounded-xl border px-2 py-1.5 text-left text-sm ${active ? "border-ink bg-ink/10" : "border-transparent hover:border-line"}`}
                    >
                      <span className="block text-[10px] uppercase tracking-[0.14em] text-muted">{item.id}</span>
                      <span className="block">{item.name}</span>
                    </button>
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
