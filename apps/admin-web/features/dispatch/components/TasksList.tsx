"use client";

import { Check } from "lucide-react";
import type { TaskItem } from "../types";

function due(iso: string | null, timeZone: string): string {
  if (!iso) return "No due date";
  const when = new Date(iso);
  if (Number.isNaN(when.getTime())) return "No due date";
  return `Due ${when.toLocaleString(undefined, { timeZone, weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}`;
}

/** Open tasks, including the ones your assistant creates from chat. */
export function TasksList({
  tasks,
  timeZone,
  canManage,
  onDone,
}: {
  tasks: TaskItem[];
  timeZone: string;
  canManage: boolean;
  onDone: (id: string) => void;
}) {
  return (
    <section aria-label="Tasks" className="mt-6 space-y-2">
      <h2 className="text-sm font-semibold">Tasks</h2>
      {tasks.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-line px-4 py-5 text-center text-sm text-muted">
          No open tasks. Ask your assistant to remind you of something and it will show up here.
        </p>
      ) : (
        <ul className="space-y-2">
          {tasks.map((task) => (
            <li key={task.id} className="glass-tile flex items-center gap-3 rounded-2xl px-4 py-2.5">
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm text-ink">{task.title}</span>
                <span className="block text-xs text-muted">{due(task.dueAt, timeZone)}</span>
              </span>
              {canManage ? (
                <button
                  type="button"
                  aria-label={`Mark done: ${task.title}`}
                  onClick={() => onDone(task.id)}
                  className="inline-flex h-8 items-center gap-1.5 rounded-full border border-ink/20 px-3 text-xs text-ink hover:bg-ink/10"
                >
                  <Check size={13} aria-hidden /> Done
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
