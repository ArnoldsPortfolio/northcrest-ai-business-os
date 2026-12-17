"use client";

import { Button } from "@/components/ui/button";
import { Check, Pencil, Trash2 } from "lucide-react";
import { useState } from "react";
import { isoToLocalInput, zonedInputToIso } from "../clock";
import type { TaskInput, TaskItem } from "../types";

const FIELD = "min-h-9 rounded-lg border border-line bg-[var(--card)] px-2 py-1 text-sm";

function due(iso: string | null, timeZone: string): string {
  if (!iso) return "No due date";
  const when = new Date(iso);
  if (Number.isNaN(when.getTime())) return "No due date";
  return `Due ${when.toLocaleString(undefined, { timeZone, weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}`;
}

/** Open tasks, including the ones your assistant creates from chat. Owners and dispatchers can add, change, move and remove them. */
export function TasksList({
  tasks,
  timeZone,
  canManage,
  onDone,
  onAdd,
  onChange,
  onDelete,
}: {
  tasks: TaskItem[];
  timeZone: string;
  canManage: boolean;
  onDone: (id: string) => void;
  onAdd: (input: TaskInput) => Promise<unknown>;
  onChange: (id: string, input: TaskInput) => Promise<unknown>;
  onDelete: (id: string) => Promise<unknown>;
}) {
  const [error, setError] = useState("");

  async function attempt(work: () => Promise<unknown>) {
    setError("");
    try {
      await work();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "That did not work");
    }
  }

  return (
    <section aria-label="Tasks" className="mt-6 space-y-2">
      <h2 className="text-sm font-semibold">Tasks</h2>
      {canManage ? <AddTask timeZone={timeZone} onAdd={(input) => attempt(() => onAdd(input))} /> : null}
      {error ? <p className="text-sm text-ink">{error}</p> : null}
      {tasks.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-line px-4 py-5 text-center text-sm text-muted">
          No open tasks. Add one here, or ask your assistant to remind you of something.
        </p>
      ) : (
        <ul className="space-y-2">
          {tasks.map((task) => (
            <TaskRow
              key={task.id}
              task={task}
              timeZone={timeZone}
              canManage={canManage}
              onDone={onDone}
              onChange={(input) => attempt(() => onChange(task.id, input))}
              onDelete={() => attempt(() => onDelete(task.id))}
            />
          ))}
        </ul>
      )}
    </section>
  );
}

function AddTask({ timeZone, onAdd }: { timeZone: string; onAdd: (input: TaskInput) => Promise<void> }) {
  const [title, setTitle] = useState("");
  const [when, setWhen] = useState("");
  return (
    <form
      className="flex flex-wrap items-center gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        const clean = title.trim();
        if (!clean) return;
        void onAdd({ title: clean, dueAt: when ? zonedInputToIso(when, timeZone) : null }).then(() => {
          setTitle("");
          setWhen("");
        });
      }}
    >
      <input
        aria-label="New task"
        placeholder="Add a task"
        className={`${FIELD} min-w-0 flex-1`}
        value={title}
        onChange={(event) => setTitle(event.target.value)}
      />
      <input aria-label="Due" type="datetime-local" className={FIELD} value={when} onChange={(event) => setWhen(event.target.value)} />
      <Button type="submit" size="sm" disabled={!title.trim()}>
        Add
      </Button>
    </form>
  );
}

function TaskRow({
  task,
  timeZone,
  canManage,
  onDone,
  onChange,
  onDelete,
}: {
  task: TaskItem;
  timeZone: string;
  canManage: boolean;
  onDone: (id: string) => void;
  onChange: (input: TaskInput) => Promise<void>;
  onDelete: () => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [asking, setAsking] = useState(false);
  const [title, setTitle] = useState(task.title);
  const [when, setWhen] = useState(task.dueAt ? isoToLocalInput(task.dueAt, timeZone) : "");
  const button = "inline-flex h-8 items-center gap-1.5 rounded-full border border-ink/20 px-3 text-xs text-ink hover:bg-ink/10";

  if (editing) {
    return (
      <li className="glass-tile flex flex-wrap items-center gap-2 rounded-2xl px-4 py-2.5">
        <input
          aria-label="Task title"
          className={`${FIELD} min-w-0 flex-1`}
          value={title}
          onChange={(event) => setTitle(event.target.value)}
        />
        <input aria-label="Due" type="datetime-local" className={FIELD} value={when} onChange={(event) => setWhen(event.target.value)} />
        <Button
          type="button"
          size="sm"
          disabled={!title.trim()}
          onClick={() =>
            void onChange({ title: title.trim(), dueAt: when ? zonedInputToIso(when, timeZone) : null }).then(() => setEditing(false))
          }
        >
          Save
        </Button>
        <Button type="button" size="sm" variant="outline" onClick={() => setEditing(false)}>
          Cancel
        </Button>
      </li>
    );
  }

  return (
    <li className="glass-tile flex flex-wrap items-center gap-3 rounded-2xl px-4 py-2.5">
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm text-ink">{task.title}</span>
        <span className="block text-xs text-muted">{due(task.dueAt, timeZone)}</span>
      </span>
      {canManage ? (
        asking ? (
          <span className="flex items-center gap-2 text-xs">
            Delete this task?
            <Button type="button" size="sm" onClick={() => void onDelete()}>
              Yes
            </Button>
            <Button type="button" size="sm" variant="outline" onClick={() => setAsking(false)}>
              No
            </Button>
          </span>
        ) : (
          <span className="flex items-center gap-2">
            <button type="button" aria-label={`Mark done: ${task.title}`} onClick={() => onDone(task.id)} className={button}>
              <Check size={13} aria-hidden /> Done
            </button>
            <button type="button" aria-label={`Edit or move: ${task.title}`} onClick={() => setEditing(true)} className={button}>
              <Pencil size={13} aria-hidden /> Move
            </button>
            <button type="button" aria-label={`Delete: ${task.title}`} onClick={() => setAsking(true)} className={button}>
              <Trash2 size={13} aria-hidden /> Delete
            </button>
          </span>
        )
      ) : null}
    </li>
  );
}
