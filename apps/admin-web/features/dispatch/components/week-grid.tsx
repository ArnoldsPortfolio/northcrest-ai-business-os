import { useEffect, useRef, useState } from "react";
import { DRAG_TYPE, type DragRef, decodeDrag, encodeDrag, minutesAtOffset } from "../move";
import { HOURS, HOUR_PX, placeTimed, sliceLabel, sliceOnDay } from "../place";
import { POINTER_DROP, type PointerDropDetail, mouseStyleDragAllowed, startPointerDrag } from "../pointer-drag";
import { civilLabel } from "../range";
import { type EntryKind, toneClass } from "../tone";

export function WeekMarks({ days, marksFor }: { days: string[]; marksFor: (day: string) => { id: string; label: string }[] }) {
  return (
    <div className="overflow-x-auto">
      <div className="grid min-w-[40rem] grid-cols-7 gap-2 md:min-w-0">
        {days.map((day) => (
          <div key={day} className="rounded-xl border border-line p-2">
            <p className="text-xs text-muted">{civilLabel(day, { weekday: "short", day: "numeric" })}</p>
            {marksFor(day).map((mark) => (
              <p key={mark.id} className={`mt-1 truncate rounded-md border border-l-4 px-1 text-xs ${toneClass("goal")}`}>
                {mark.label}
              </p>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

export type TimedEntry = {
  id: string;
  title: string;
  startsAt: string;
  endsAt: string;
  meta: string;
  kind?: EntryKind;
  onOpen: () => void;
  drag?: DragRef;
};

export type DropEntry = (ref: DragRef, day: string, minutes: number | null) => void;
export type CreateAt = (day: string, minutes: number) => void;

export function WeekGrid({
  days,
  today,
  timeZone,
  entriesFor,
  onDropEntry,
  onCreateAt,
}: {
  days: string[];
  today: string;
  timeZone: string;
  entriesFor: (day: string) => TimedEntry[];
  onDropEntry?: DropEntry;
  onCreateAt?: CreateAt;
}) {
  const single = days.length === 1;
  return (
    <div className="overflow-x-auto">
      <div className={single ? "" : "min-w-[40rem] md:min-w-0"}>
        <div className="grid" style={{ gridTemplateColumns: `3.5rem repeat(${days.length}, minmax(0, 1fr))` }}>
          <div />
          {days.map((day) => (
            <div
              key={day}
              className={`border-b border-line px-1 py-2 text-center text-xs ${day === today ? "font-semibold" : "text-muted"}`}
            >
              <div>{civilLabel(day, { weekday: "short" })}</div>
              <div className="text-sm text-ink">{civilLabel(day, { day: "numeric" })}</div>
            </div>
          ))}
          <HourRail />
          {days.map((day) => (
            <DayColumn
              key={day}
              day={day}
              entries={entriesFor(day)}
              timeZone={timeZone}
              onDropEntry={onDropEntry}
              onCreateAt={onCreateAt}
            />
          ))}
        </div>
      </div>
    </div>
  );
}

function HourRail() {
  return (
    <div className="relative" style={{ height: HOURS.length * HOUR_PX }}>
      {HOURS.map((hour, index) => (
        <div key={hour} className="absolute right-1 text-[10px] text-muted" style={{ top: index * HOUR_PX - 6 }}>
          {hourLabel(hour)}
        </div>
      ))}
    </div>
  );
}

function DayColumn({
  day,
  entries,
  timeZone,
  onDropEntry,
  onCreateAt,
}: { day: string; entries: TimedEntry[]; timeZone: string; onDropEntry?: DropEntry; onCreateAt?: CreateAt }) {
  const [over, setOver] = useState(false);
  const column = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const element = column.current;
    if (!element || !onDropEntry) return;
    const handle = (event: Event) => {
      const { ref, clientY } = (event as CustomEvent<PointerDropDetail>).detail;
      onDropEntry(ref, day, minutesAtOffset(clientY - element.getBoundingClientRect().top));
    };
    element.addEventListener(POINTER_DROP, handle);
    return () => element.removeEventListener(POINTER_DROP, handle);
  }, [day, onDropEntry]);
  const outside = entries.filter((entry) => {
    const slice = sliceOnDay(entry.startsAt, entry.endsAt, day, timeZone);
    return placeTimed(slice.start, slice.end).kind === "outside";
  });
  return (
    // biome-ignore lint/a11y/useKeyWithClickEvents: a pointer shortcut. Keyboard users add entries with the New button.
    <div
      ref={column}
      data-drop-day={onDropEntry ? day : undefined}
      className={`relative border-l border-line data-[drop-over]:bg-ink/10 ${over ? "bg-ink/5" : ""}`}
      style={{ height: HOURS.length * HOUR_PX }}
      onClick={(event) => {
        // Only a click on empty space starts a new entry. A click on an entry opens that entry.
        if (!onCreateAt || (event.target as HTMLElement).closest("button")) return;
        onCreateAt(day, minutesAtOffset(event.clientY - event.currentTarget.getBoundingClientRect().top));
      }}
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
        onDropEntry(ref, day, minutesAtOffset(event.clientY - event.currentTarget.getBoundingClientRect().top));
      }}
    >
      {HOURS.map((hour) => (
        <div key={hour} className="border-b border-line/70" style={{ height: HOUR_PX }} />
      ))}
      {entries.map((entry, index) => (
        <WeekBlock key={entry.id} day={day} entry={entry} index={index} timeZone={timeZone} />
      ))}
      {outside.length > 0 ? <p className="sr-only">{outside.map((entry) => entry.title).join(", ")} fall outside 7 AM to 7 PM.</p> : null}
    </div>
  );
}

function WeekBlock({ day, entry, index, timeZone }: { day: string; entry: TimedEntry; index: number; timeZone: string }) {
  const slice = sliceOnDay(entry.startsAt, entry.endsAt, day, timeZone);
  const placed = placeTimed(slice.start, slice.end);
  if (placed.kind === "outside") {
    return (
      <button
        type="button"
        onClick={entry.onOpen}
        {...dragProps(entry)}
        className={`absolute left-1 right-1 rounded-md border border-dashed border-ink/40 glass-card px-1 py-0.5 text-left text-[10px] leading-tight ${entry.drag ? "touch-none [&_*]:touch-none" : ""}`}
        style={{ top: placed.side === "before" ? 0 : undefined, bottom: placed.side === "after" ? 0 : undefined }}
      >
        <span className="block truncate">{sliceLabel(entry.startsAt, entry.endsAt, day, timeZone)}</span>
        <span className="block truncate">{entry.title}</span>
      </button>
    );
  }
  return (
    <button
      type="button"
      onClick={entry.onOpen}
      {...dragProps(entry)}
      className={`absolute overflow-hidden rounded-md border border-l-4 px-1 py-0.5 text-left text-[10px] leading-tight sm:text-xs ${toneClass(entry.kind)} ${entry.drag ? "touch-none [&_*]:touch-none" : ""}`}
      style={{ top: placed.top, height: placed.height, left: 4 + index * 4, right: 4 }}
    >
      <span className="block truncate font-medium">{entry.title}</span>
      <span className="block truncate">{entry.meta}</span>
    </button>
  );
}

/** An entry the owner may move can be picked up. The drag carries only its kind and id. */
export function dragProps(entry: { drag?: DragRef }) {
  const ref = entry.drag;
  if (!ref) return {};
  return {
    draggable: true,
    onPointerDown: (event: React.PointerEvent) => startPointerDrag(event, ref, "Moving"),
    onDragStart: (event: React.DragEvent) => {
      if (!mouseStyleDragAllowed()) {
        event.preventDefault();
        return;
      }
      event.dataTransfer.setData(DRAG_TYPE, encodeDrag(ref));
      event.dataTransfer.effectAllowed = "move";
    },
  };
}

function hourLabel(hour: number): string {
  const suffix = hour < 12 ? "AM" : "PM";
  const face = hour % 12 || 12;
  return `${face} ${suffix}`;
}
