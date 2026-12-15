import { isQuarterMarker } from "../place";
import { civilLabel, sameMonth } from "../range";
import type { GoalItem } from "../types";

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

export function MonthGrid({
  anchor,
  days,
  today,
  chipsFor,
  goals,
  onOpenDay,
  onOpenGoal,
}: {
  anchor: string;
  days: string[];
  today: string;
  chipsFor: (day: string) => { id: string; label: string; onOpen: () => void }[];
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
}: {
  day: string;
  anchor: string;
  today: string;
  chips: { id: string; label: string; onOpen: () => void }[];
  markers: GoalItem[];
  onOpenDay: (day: string) => void;
  onOpenGoal: (goal: GoalItem) => void;
}) {
  const shown = chips.slice(0, 3);
  const extra = chips.length - shown.length;
  const muted = sameMonth(day, anchor) ? "text-ink" : "text-muted";
  const ring = day === today ? "ring-1 ring-ink" : "";
  return (
    <div className={`min-h-16 rounded-lg bg-ink/[0.03] p-1 sm:min-h-24 ${ring}`}>
      <button type="button" onClick={() => onOpenDay(day)} className={`mb-1 text-xs ${muted}`}>
        {civilLabel(day, { day: "numeric" })}
      </button>
      <div className="flex flex-col gap-0.5">
        {markers.map((goal) => (
          <button key={goal.id} type="button" onClick={() => onOpenGoal(goal)} className="truncate text-left text-[10px] text-muted">
            Q{goal.quarter} {goal.title}
          </button>
        ))}
        {shown.map((chip) => (
          <button
            key={chip.id}
            type="button"
            onClick={chip.onOpen}
            title={chip.label}
            className="line-clamp-2 whitespace-normal rounded-md border border-ink/25 px-1 text-left text-[10px] leading-tight hover:bg-ink/5 sm:text-xs"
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
