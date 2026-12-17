"use client";

import { Button } from "@/components/ui/button";
import { ArrowDown, ArrowUp, Columns2, Eye, EyeOff, GripVertical, RectangleHorizontal } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import { DEFAULT_LAYOUT, WIDGET_TITLES, type WidgetId, type WidgetSlot, moveSlot, patchSlot, readLayout, writeLayout } from "./layout";

/** Saved layout, read after mount so the server and browser first render match. */
export function useDashboardLayout() {
  const [layout, setLayout] = useState<WidgetSlot[]>(DEFAULT_LAYOUT);
  useEffect(() => setLayout(readLayout()), []);
  const update = (next: WidgetSlot[]) => {
    setLayout(next);
    writeLayout(next);
  };
  return { layout, update };
}

/** Cards on a two-column board. In edit mode: drag, nudge, resize or hide each card. */
export function CustomizeGrid({
  widgets,
  editing,
  layout,
  update,
}: {
  widgets: Record<WidgetId, ReactNode>;
  editing: boolean;
  layout: WidgetSlot[];
  update: (next: WidgetSlot[]) => void;
}) {
  const [dragFrom, setDragFrom] = useState<number | null>(null);
  const shown = layout.map((slot, index) => ({ slot, index })).filter(({ slot }) => editing || !slot.hidden);
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {shown.map(({ slot, index }) => (
        <section
          key={slot.id}
          aria-label={WIDGET_TITLES[slot.id]}
          draggable={editing}
          onDragStart={() => setDragFrom(index)}
          onDragOver={(event) => editing && event.preventDefault()}
          onDrop={() => {
            if (dragFrom !== null) update(moveSlot(layout, dragFrom, index));
            setDragFrom(null);
          }}
          onDragEnd={() => setDragFrom(null)}
          className={`min-w-0 ${slot.span === 2 ? "lg:col-span-2" : ""} ${editing ? "rounded-xl outline-dashed outline-2 outline-offset-2 outline-[rgb(var(--fg)/0.25)]" : ""} ${slot.hidden ? "opacity-40" : ""}`}
        >
          {editing ? <EditBar slot={slot} index={index} layout={layout} update={update} /> : null}
          <div className={editing ? "pointer-events-none select-none" : ""}>{widgets[slot.id]}</div>
        </section>
      ))}
    </div>
  );
}

function EditBar({
  slot,
  index,
  layout,
  update,
}: { slot: WidgetSlot; index: number; layout: WidgetSlot[]; update: (next: WidgetSlot[]) => void }) {
  const name = WIDGET_TITLES[slot.id];
  const btn = "grid h-8 w-8 place-items-center rounded-md hover:bg-[var(--card)] disabled:opacity-30";
  return (
    <div className="mb-1.5 flex items-center gap-1 rounded-lg bg-[var(--card)] px-2 py-1 text-sm">
      <GripVertical className="h-4 w-4 cursor-grab text-muted" aria-hidden />
      <span className="mr-auto font-medium">{name}</span>
      <button
        type="button"
        className={btn}
        disabled={index === 0}
        aria-label={`Move ${name} up`}
        onClick={() => update(moveSlot(layout, index, index - 1))}
      >
        <ArrowUp className="h-4 w-4" />
      </button>
      <button
        type="button"
        className={btn}
        disabled={index === layout.length - 1}
        aria-label={`Move ${name} down`}
        onClick={() => update(moveSlot(layout, index, index + 1))}
      >
        <ArrowDown className="h-4 w-4" />
      </button>
      <button
        type="button"
        className={btn}
        aria-label={slot.span === 2 ? `Make ${name} half width` : `Make ${name} full width`}
        onClick={() => update(patchSlot(layout, slot.id, { span: slot.span === 2 ? 1 : 2 }))}
      >
        {slot.span === 2 ? <Columns2 className="h-4 w-4" /> : <RectangleHorizontal className="h-4 w-4" />}
      </button>
      <button
        type="button"
        className={btn}
        aria-label={slot.hidden ? `Show ${name}` : `Hide ${name}`}
        onClick={() => update(patchSlot(layout, slot.id, { hidden: !slot.hidden }))}
      >
        {slot.hidden ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
      </button>
    </div>
  );
}

export function EditToggle({ editing, onToggle, onReset }: { editing: boolean; onToggle: () => void; onReset: () => void }) {
  return (
    <div className="flex gap-2">
      {editing ? (
        <Button type="button" variant="ghost" onClick={onReset}>
          Reset
        </Button>
      ) : null}
      <Button type="button" variant={editing ? "default" : "outline"} onClick={onToggle}>
        {editing ? "Done" : "Customize"}
      </Button>
    </div>
  );
}
