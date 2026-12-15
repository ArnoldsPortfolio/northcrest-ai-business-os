"use client";

import { useSession } from "@/features/shell/session-context";
import { canEditCanvas } from "../monitor/status";
import { ownerTitle } from "../plain-labels";
import { sectorColor } from "../studio/sectors";
import { type CatalogNode, groupBySector, paletteItems } from "../view-model";

export function NodeCatalog({
  items,
  onPlace,
}: {
  items: CatalogNode[];
  onPlace: (nodeKey: string, title: string) => void;
}) {
  const technical = canEditCanvas(useSession().session.role);
  const groups = groupBySector(paletteItems(items));
  return (
    <aside className="absolute right-3 top-3 z-20 flex max-h-[70%] w-72 flex-col rounded-2xl border border-white/15 bg-[#161616] p-3 shadow-2xl">
      <h2 className="text-xs font-semibold uppercase tracking-[0.16em] text-white/50">Steps</h2>
      <div className="mt-2 space-y-3 overflow-auto">
        {groups.map((group) => (
          <section key={group.sector}>
            <h3 className="text-[10px] font-semibold uppercase tracking-[0.16em]" style={{ color: sectorColor(group.sector) }}>
              {group.sector}
            </h3>
            <ul className="mt-1 space-y-1">
              {group.items.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    draggable
                    onDragStart={(event) => {
                      event.dataTransfer.setData("application/northcrest-node", item.id);
                      event.dataTransfer.setData("application/northcrest-label", item.name);
                      event.dataTransfer.effectAllowed = "move";
                    }}
                    onClick={() => onPlace(item.id, item.name)}
                    className="w-full rounded-xl border border-transparent px-2 py-1.5 text-left hover:border-white/20"
                  >
                    {technical ? (
                      <span className="block text-[10px] uppercase tracking-[0.14em] text-white/45">
                        {item.id} · {item.badge}
                      </span>
                    ) : (
                      <span className="block text-[10px] text-white/45">{item.badge === "Ready" ? "Ready" : "Coming soon"}</span>
                    )}
                    <span className="block whitespace-normal break-words text-sm text-white">{ownerTitle(item.name, technical)}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </aside>
  );
}
