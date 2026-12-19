"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useState } from "react";
import { type Member, type Task, dayValue, dueLabel, endOfDay } from "./mail";

type Props = {
  tasks: Task[];
  members: Member[];
  busy: boolean;
  onConfirm: (id: string, fields: { title: string; due_at: string | null; owner_id: string | null }) => void;
  onDismiss: (id: string) => void;
  onComplete: (id: string) => void;
  onAdd: (fields: { title: string; due_at: string | null; owner_id: string | null }) => void;
};

/** Tasks found in the conversation. A suggestion is only a suggestion until a person confirms it. */
export function TaskPanel({ tasks, members, busy, onConfirm, onDismiss, onComplete, onAdd }: Props) {
  const [adding, setAdding] = useState("");
  const suggested = tasks.filter((task) => task.status === "suggested");
  const rest = tasks.filter((task) => task.status !== "suggested");
  return (
    <section aria-label="Tasks" className="space-y-2 rounded-2xl border border-line p-3">
      <h3 className="text-sm font-medium">Tasks from this conversation</h3>
      {tasks.length === 0 ? <p className="text-xs text-muted">No tasks found. Add one if something needs doing.</p> : null}
      {suggested.map((task) => (
        <SuggestedTask key={task.id} task={task} members={members} busy={busy} onConfirm={onConfirm} onDismiss={onDismiss} />
      ))}
      <ul className="space-y-1">
        {rest.map((task) => (
          <li key={task.id} className="flex flex-wrap items-center gap-2 text-sm">
            <input
              type="checkbox"
              aria-label={`Done: ${task.title}`}
              checked={task.status === "done"}
              disabled={busy || task.status === "done"}
              onChange={() => onComplete(task.id)}
            />
            <span className={task.status === "done" ? "line-through" : ""}>{task.title}</span>
            <span className="text-xs text-muted">
              {dueLabel(task.due_at)} · {task.owner_name ?? "No owner"}
            </span>
          </li>
        ))}
      </ul>
      <form
        className="flex flex-wrap items-center gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (adding.trim()) {
            onAdd({ title: adding, due_at: null, owner_id: null });
            setAdding("");
          }
        }}
      >
        <input
          aria-label="New task"
          className="min-w-[10rem] flex-1 rounded-xl border border-line bg-transparent px-2 py-1 text-sm"
          placeholder="Add a task"
          value={adding}
          onChange={(event) => setAdding(event.target.value)}
        />
        <Button type="submit" size="sm" variant="outline" disabled={busy || !adding.trim()}>
          Add task
        </Button>
      </form>
    </section>
  );
}

function SuggestedTask({
  task,
  members,
  busy,
  onConfirm,
  onDismiss,
}: Pick<Props, "members" | "busy" | "onConfirm" | "onDismiss"> & { task: Task }) {
  const [title, setTitle] = useState(task.title);
  const [due, setDue] = useState(dayValue(task.due_at));
  const [owner, setOwner] = useState(task.owner_id ?? "");
  return (
    <div className="space-y-1.5 rounded-xl border border-dashed border-ink/40 p-2">
      <Badge tone="warn">Suggested task</Badge>
      <p className="text-xs text-muted">From: "{task.source_text}"</p>
      <div className="flex flex-wrap items-center gap-2">
        <input
          aria-label="Task title"
          className="min-w-[10rem] flex-1 rounded-xl border border-line bg-transparent px-2 py-1 text-sm"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
        />
        <input
          type="date"
          aria-label="Task due date"
          className="rounded-xl border border-line bg-transparent px-2 py-1 text-sm"
          value={due}
          onChange={(event) => setDue(event.target.value)}
        />
        <select
          aria-label="Task owner"
          className="rounded-xl border border-line bg-transparent px-2 py-1 text-sm"
          value={owner}
          onChange={(event) => setOwner(event.target.value)}
        >
          <option value="">No owner</option>
          {members.map((member) => (
            <option key={member.id} value={member.id}>
              {member.full_name}
            </option>
          ))}
        </select>
      </div>
      <div className="flex gap-2">
        <Button
          size="sm"
          disabled={busy || !title.trim()}
          onClick={() => onConfirm(task.id, { title, due_at: due ? endOfDay(due) : null, owner_id: owner || null })}
        >
          Confirm task
        </Button>
        <Button size="sm" variant="ghost" disabled={busy} onClick={() => onDismiss(task.id)}>
          Dismiss
        </Button>
      </div>
    </div>
  );
}
