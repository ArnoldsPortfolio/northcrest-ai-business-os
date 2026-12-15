"use client";

import { AgentOrb } from "@/components/agent-orb/AgentOrb";
import type { OrbState } from "@/components/agent-orb/orb";
import { CalendarRange, Phone, Receipt, Send } from "lucide-react";
import type { ComponentType } from "react";
import { QUICK_ACTIONS, type QuickId } from "./actions";
import { figureText, type GlanceFigures } from "./glance";

const ICONS: Record<QuickId, ComponentType<{ size?: number; "aria-hidden"?: boolean }>> = {
  "call-list": Phone,
  "follow-up": Send,
  jobs: CalendarRange,
  invoice: Receipt,
};

export function HomeHero({
  hello,
  glance,
  loading,
  showOwed,
  orbState,
  onQuick,
  onChip,
  chips,
}: {
  hello: string;
  glance: GlanceFigures | null;
  loading: boolean;
  showOwed: boolean;
  orbState: OrbState;
  onQuick: (id: QuickId) => void;
  onChip: (text: string) => void;
  chips: readonly string[];
}) {
  const tiles = [
    { label: "Leads today", value: loading ? "…" : figureText(glance?.leadsToday ?? null, false) },
    { label: "Quotes out", value: loading ? "…" : figureText(glance?.quotesOut ?? null, true) },
    ...(showOwed ? [{ label: "Owed", value: loading ? "…" : figureText(glance?.owed ?? null, true) }] : []),
  ];
  return (
    <div className="flex flex-col gap-5">
      <div className="flex justify-center py-2">
        <AgentOrb agent="assistant" state={orbState} size={96} />
      </div>
      <div>
        <h1 className="text-center text-3xl font-semibold tracking-tight text-ink md:text-4xl">{hello}</h1>
        <p className="mt-1 text-center font-serif text-2xl italic text-ink/90 md:text-3xl">what should we close today?</p>
      </div>
      <div className={showOwed ? "grid grid-cols-3 gap-2" : "grid grid-cols-2 gap-2"}>
        {tiles.map((tile) => (
          <div key={tile.label} className="glass-tile rounded-3xl px-3 py-3">
            <p className="text-[11px] uppercase tracking-[0.14em] text-muted">{tile.label}</p>
            <p className="mt-1 text-lg font-semibold text-ink">{tile.value}</p>
          </div>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-3">
        {QUICK_ACTIONS.map((action) => {
          const Icon = ICONS[action.id];
          return (
            <button
              key={action.id}
              type="button"
              onClick={() => onQuick(action.id)}
              className="glass-tile flex min-h-24 flex-col items-start justify-between rounded-3xl p-4 text-left transition-transform duration-200 hover:-translate-y-0.5"
            >
              <Icon size={18} aria-hidden />
              <span className="text-sm font-medium text-ink">{action.label}</span>
            </button>
          );
        })}
      </div>
      <div className="flex gap-2 overflow-x-auto pb-1" aria-label="Suggestions">
        {chips.map((chip) => (
          <button
            key={chip}
            type="button"
            onClick={() => onChip(chip)}
            className="shrink-0 rounded-full border border-ink/15 bg-ink/10 px-3 py-1.5 text-sm text-ink"
          >
            {chip}
          </button>
        ))}
      </div>
    </div>
  );
}
