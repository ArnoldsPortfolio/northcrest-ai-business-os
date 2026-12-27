import { useEffect, useRef, useState } from "react";
import { DRAG_TYPE, type DragRef, decodeDrag } from "../move";
import { isQuarterMarker } from "../place";
import { POINTER_DROP } from "../pointer-drag";
import { civilLabel, sameMonth } from "../range";
import { type EntryKind, toneClass } from "../tone";
import type { GoalItem } from "../types";
import { type DropEntry, dragProps } from "./week-grid";

type Chip = { id: string; label: string; kind?: EntryKind; onOpen: () => void; drag?: DragRef };

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

export function MonthGrid({
  anchor,
  days,
  today,
  chipsFor,
  goals,
  onOpenDay,
  onOpenGoal,
  onDropEntry,
  onCreate,
}: {
  onDropEntry?: DropEntry;
  onCreate?: (day: string) => void;
  anchor: string;
  days: string[];
  today: string;
  chipsFor: (day: string) => Chip[];
  goals: GoalItem[];
  onOpenDay: (day: string) => void;
  onOpenGoal: (goal: GoalItem) => void;
}) {
  return (
    <div className="overflow-x-auto">
      <div className="min-w-[24rem] md:min-w-0">
        <div className="grid grid-cols-7 gap-px text-center text-[10px] uppercase tracking-wide text-muted sm:text-xs">
          {WEEKDAYS.map((name) => (
            <div key={name} className="py-1">
              {name}
            </div>
          ))}
        </div>
        <div className="grid grid-cols-7 gap-px">
          {days.map((day) => (
            <MonthCell
              key={day}
              day={day}
              anchor={anchor}
              today={today}
              chips={chipsFor(day)}
              markers={goals.filter((goal) => isQuarterMarker(day, goal.year, goal.quarter))}
              onOpenDay={onOpenDay}
              onOpenGoal={onOpenGoal}
              onDropEntry={onDropEntry}
              onCreate={onCreate}
            />
          ))}
        </div>
      </div>
    </div>
  );
}

function MonthCell({
  day,
  anchor,
  today,
  chips,
  markers,
  onOpenDay,
  onOpenGoal,
  onDropEntry,
  onCreate,
}: {
  onDropEntry?: DropEntry;
  onCreate?: (day: string) => void;
  day: string;
  anchor: string;
  today: string;
  chips: Chip[];
  markers: GoalItem[];
  onOpenDay: (day: string) => void;
  onOpenGoal: (goal: GoalItem) => void;
}) {
  const shown = chips.slice(0, 3);
  const extra = chips.length - shown.length;
  const muted = sameMonth(day, anchor) ? "text-ink" : "text-muted";
  const [over, setOver] = useState(false);
  const ring = day === today ? "ring-1 ring-ink" : "";
  const cell = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const element = cell.current;
    if (!element || !onDropEntry) return;
    const handle = (event: Event) => onDropEntry((event as CustomEvent<{ ref: DragRef }>).detail.ref, day, null);
    element.addEventListener(POINTER_DROP, handle);
    return () => element.removeEventListener(POINTER_DROP, handle);
  }, [day, onDropEntry]);
  return (
    // biome-ignore lint/a11y/useKeyWithClickEvents: a pointer shortcut. Keyboard users add entries with the New button.
    <div
      ref={cell}
      data-drop-day={onDropEntry ? day : undefined}
      onClick={(event) => {
        if (onCreate && !(event.target as HTMLElement).closest("button")) onCreate(day);
      }}
      className={`min-h-16 rounded-lg p-1 data-[drop-over]:bg-ink/15 sm:min-h-24 ${over ? "bg-ink/15" : "bg-ink/[0.03]"} ${ring}`}
      onDragOver={(event) => {
        if (!onDropEntry || !event.dataTransfer.types.includes(DRAG_TYPE)) return;
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(event) => {
        setOver(false);
        const ref = decodeDrag(event.dataTransfer.getData(DRAG_TYPE));
        if (!ref || !onDropEntry) return;
        event.preventDefault();
        onDropEntry(ref, day, null);
      }}
    >
      <button type="button" onClick={() => onOpenDay(day)} className={`mb-1 text-xs ${muted}`}>
        {civilLabel(day, { day: "numeric" })}
      </button>
      <div className="flex flex-col gap-0.5">
        {markers.map((goal) => (
          <button
            key={goal.id}
            type="button"
            onClick={() => onOpenGoal(goal)}
            className={`truncate rounded-md border border-l-4 px-1 text-left text-[10px] ${toneClass("goal")}`}
          >
            Q{goal.quarter} {goal.title}
          </button>
        ))}
        {shown.map((chip) => (
          <button
            key={chip.id}
            type="button"
            onClick={chip.onOpen}
            {...dragProps(chip)}
            title={chip.label}
            className={`line-clamp-2 whitespace-normal rounded-md border border-l-4 px-1 text-left text-[10px] leading-tight sm:text-xs ${toneClass(chip.kind)} ${chip.drag ? "touch-none [&_*]:touch-none" : ""}`}
          >
            {chip.label}
          </button>
        ))}
        {extra > 0 ? (
          <button type="button" onClick={() => onOpenDay(day)} className="text-left text-[10px] text-muted">
            +{extra} more
          </button>
        ) : null}
      </div>
    </div>
  );
}
