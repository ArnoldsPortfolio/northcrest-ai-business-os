import { quarterLabel, statusWord } from "../place";
import type { GoalItem } from "../types";

export function QuarterStrip({ goals, canManage, onOpen }: { goals: GoalItem[]; canManage: boolean; onOpen: (goal: GoalItem) => void }) {
  if (goals.length === 0) return null;
  return (
    <ul className="mb-3 grid gap-2 sm:grid-cols-2">
      {goals.map((goal) => (
        <li key={goal.id}>
          <button type="button" onClick={() => onOpen(goal)} className="raised w-full rounded-2xl p-3 text-left">
            <span className="text-xs text-muted">{quarterLabel(goal.year, goal.quarter)}</span>
            <span className="mt-0.5 block text-sm font-medium">{goal.title}</span>
            <span className="mt-2 block h-1.5 overflow-hidden rounded-full bg-ink/10" aria-hidden>
              <span className="block h-full bg-ink" style={{ width: `${goal.progress}%` }} />
            </span>
            <span className="mt-1 block text-xs text-muted">
              {goal.progress}% · {statusWord(goal.status)}
              {canManage ? " · Edit" : ""}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
