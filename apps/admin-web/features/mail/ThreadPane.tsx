"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { ArrowLeft, BellOff, Check, Paperclip, RotateCcw, Star } from "lucide-react";
import { useEffect, useState } from "react";
import { QuickReplies } from "./QuickReplies";
import { TaskPanel } from "./TaskPanel";
import {
  type Member,
  PRIORITY_LABEL,
  type Priority,
  STATUS_LABEL,
  type Thread,
  age,
  dayValue,
  endOfDay,
  followUpLabel,
  localInputValue,
  priorityTone,
  snoozeChoices,
  waited,
} from "./mail";

type Props = {
  threadId: string;
  members: Member[];
  categories: string[];
  myName: string;
  onBack: () => void;
  onChanged: (message: string) => void;
};

/** One conversation with the four quick actions: reply, assign, snooze, resolve. */
export function ThreadPane({ threadId, members, categories, myName, onBack, onChanged }: Props) {
  const [thread, setThread] = useState<Thread | null>(null);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [remind, setRemind] = useState("3");
  const [note, setNote] = useState("");
  const [customSnooze, setCustomSnooze] = useState("");
  const [newCategory, setNewCategory] = useState("");

  useEffect(() => {
    setThread(null);
    setError("");
    setDraft("");
    setNote("");
    api<Thread>(`/v1/mail/threads/${threadId}`)
      .then(setThread)
      .catch(() => setError("This conversation could not load."));
  }, [threadId]);

  async function act(path: string, body: unknown, done: string) {
    setBusy(true);
    setError("");
    try {
      const next = await api<Thread>(path.startsWith("/") ? path : `/v1/mail/threads/${threadId}/${path}`, {
        method: "POST",
        body: JSON.stringify(body ?? {}),
      });
      setThread(next);
      onChanged(done);
      return true;
    } catch (reason) {
      setError(readable(reason));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function markImportant(flag: boolean) {
    if (!thread) return;
    setBusy(true);
    try {
      await api("/v1/mail/contacts/important", { method: "POST", body: JSON.stringify({ email: thread.contact_email, important: flag }) });
      setThread(await api<Thread>(`/v1/mail/threads/${threadId}`));
      onChanged(flag ? "Marked important" : "No longer marked important");
    } catch (reason) {
      setError(readable(reason));
    } finally {
      setBusy(false);
    }
  }

  async function addCategory() {
    setBusy(true);
    try {
      await api("/v1/mail/categories", { method: "POST", body: JSON.stringify({ name: newCategory }) });
      const added = newCategory;
      setNewCategory("");
      await act("category", { category: added }, `Category set to ${added}`);
    } catch (reason) {
      setError(readable(reason));
      setBusy(false);
    }
  }

  async function addNote() {
    if (await act("notes", { body: note }, "Note added for the team")) setNote("");
  }

  const gmail = ["gmail", "outlook", "imap"].includes(thread?.account_provider ?? "");

  async function send() {
    const days = remind ? Number(remind) : null;
    if (
      await act(
        "reply",
        { body: draft, follow_up_days: days },
        gmail ? `Reply sent from ${thread?.account_address}` : "Reply saved on the conversation",
      )
    )
      setDraft("");
  }

  if (error && !thread) {
    return (
      <div className="space-y-3 p-4">
        <BackButton onBack={onBack} />
        <p role="alert" className="text-sm">
          {error}
        </p>
      </div>
    );
  }
  if (!thread) {
    return (
      <div className="space-y-3 p-4">
        <BackButton onBack={onBack} />
        <p className="text-sm text-muted">Loading conversation…</p>
      </div>
    );
  }
  const closed = thread.status === "resolved";
  return (
    <div className="flex h-full flex-col gap-3 p-4">
      <BackButton onBack={onBack} />
      <header className="space-y-1">
        <h2 className="display text-xl leading-tight">{thread.subject}</h2>
        <p className="text-sm">
          {thread.contact_name || thread.contact_email} · {thread.contact_email}
        </p>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge tone={priorityTone(thread.priority)}>{PRIORITY_LABEL[thread.priority]}</Badge>
          <Badge tone="info">{STATUS_LABEL[thread.status]}</Badge>
          <Badge>{thread.category}</Badge>
          <Badge>Received at {thread.account_label}</Badge>
        </div>
        <p className="text-sm">
          <span className="font-medium">Why this priority:</span> {thread.priority_reason || "No reason recorded."}
        </p>
        <p className="text-sm">
          <span className="font-medium">Next:</span> {thread.next_action}
        </p>
      </header>

      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Conversation actions">
        <label className="flex items-center gap-1.5 text-sm">
          Owner
          <select
            aria-label="Assign to"
            className="rounded-xl border border-line bg-transparent px-2 py-1 text-sm"
            value={thread.owner_id ?? ""}
            disabled={busy}
            onChange={(event) => act("assign", { user_id: event.target.value || null }, event.target.value ? "Assigned" : "Now unassigned")}
          >
            <option value="">Unassigned</option>
            {members.map((member) => (
              <option key={member.id} value={member.id}>
                {member.full_name}
              </option>
            ))}
          </select>
        </label>
        {thread.status === "snoozed" || closed ? (
          <Button size="sm" variant="outline" disabled={busy} onClick={() => act("reopen", {}, closed ? "Reopened" : "Snooze cancelled")}>
            <RotateCcw size={14} aria-hidden /> {closed ? "Reopen" : "Cancel snooze"}
          </Button>
        ) : (
          <>
            {snoozeChoices().map((choice) => (
              <Button
                key={choice.label}
                size="sm"
                variant="outline"
                disabled={busy}
                onClick={() => act("snooze", { until: choice.until.toISOString() }, `Snoozed: ${choice.label.toLowerCase()}`)}
              >
                <BellOff size={14} aria-hidden /> {choice.label}
              </Button>
            ))}
            <input
              type="datetime-local"
              aria-label="Snooze until"
              className="rounded-xl border border-line bg-transparent px-2 py-1 text-sm"
              min={localInputValue(new Date())}
              value={customSnooze}
              onChange={(event) => setCustomSnooze(event.target.value)}
            />
            <Button
              size="sm"
              variant="outline"
              disabled={busy || !customSnooze}
              onClick={() => act("snooze", { until: new Date(customSnooze).toISOString() }, "Snoozed until the time you picked")}
            >
              Snooze to that time
            </Button>
            <Button size="sm" disabled={busy} onClick={() => act("resolve", {}, "Marked resolved")}>
              <Check size={14} aria-hidden /> Resolve
            </Button>
          </>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Priority and follow-up">
        <label className="flex items-center gap-1.5 text-sm">
          Priority
          <select
            aria-label="Priority"
            className="rounded-xl border border-line bg-transparent px-2 py-1 text-sm"
            value={thread.priority_manual ? thread.priority : ""}
            disabled={busy}
            onChange={(event) =>
              act(
                "priority",
                { priority: event.target.value || null },
                event.target.value ? "Priority set by you" : "Priority is automatic again",
              )
            }
          >
            <option value="">Automatic ({PRIORITY_LABEL[thread.priority]})</option>
            {(Object.keys(PRIORITY_LABEL) as Priority[]).map((level) => (
              <option key={level} value={level}>
                {PRIORITY_LABEL[level]}
              </option>
            ))}
          </select>
        </label>
        <Button
          size="sm"
          variant="outline"
          disabled={busy}
          aria-pressed={thread.contact_important}
          onClick={() => markImportant(!thread.contact_important)}
        >
          <Star size={14} aria-hidden /> {thread.contact_important ? "Important contact" : "Mark contact important"}
        </Button>
        {!closed ? (
          <Button
            size="sm"
            variant="outline"
            disabled={busy}
            onClick={() =>
              act(
                "needs-reply",
                { needs_reply: !thread.needs_reply },
                thread.needs_reply ? "Marked: no reply needed" : "Added to Needs reply",
              )
            }
          >
            {thread.needs_reply ? "No reply needed" : "Needs a reply"}
          </Button>
        ) : null}
        <label className="flex items-center gap-1.5 text-sm">
          Category
          <select
            aria-label="Category"
            className="rounded-xl border border-line bg-transparent px-2 py-1 text-sm"
            value={thread.category_manual ? thread.category : ""}
            disabled={busy}
            onChange={(event) =>
              act(
                "category",
                { category: event.target.value || null },
                event.target.value ? "Category set by you" : "Category is automatic again",
              )
            }
          >
            <option value="">Automatic ({thread.category})</option>
            {categories.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <form
          className="flex items-center gap-1.5"
          onSubmit={(event) => {
            event.preventDefault();
            if (newCategory.trim()) addCategory();
          }}
        >
          <input
            aria-label="New category"
            className="w-32 rounded-xl border border-line bg-transparent px-2 py-1 text-sm"
            placeholder="New category"
            value={newCategory}
            onChange={(event) => setNewCategory(event.target.value)}
          />
          <Button type="submit" size="sm" variant="outline" disabled={busy || !newCategory.trim()}>
            Add
          </Button>
        </form>
        {!closed ? (
          <label className="flex items-center gap-1.5 text-sm">
            Follow up
            <input
              type="date"
              aria-label="Follow-up date"
              className="rounded-xl border border-line bg-transparent px-2 py-1 text-sm"
              value={dayValue(thread.follow_up_at)}
              disabled={busy}
              onChange={(event) =>
                act(
                  "follow-up",
                  { at: event.target.value ? endOfDay(event.target.value) : null },
                  event.target.value ? "Follow-up date set" : "Follow-up cleared",
                )
              }
            />
          </label>
        ) : null}
      </div>
      {thread.follow_up_at ? <p className="text-sm font-medium">{followUpLabel(thread.follow_up_at, thread.overdue)}</p> : null}
      {thread.needs_reply ? <p className="text-sm">Waiting for you {waited(thread.last_message_at)}.</p> : null}

      <ol className="min-h-0 flex-1 space-y-2 overflow-y-auto" aria-label="Messages">
        {(thread.messages ?? []).map((message) => (
          <li key={message.id} className={`rounded-2xl p-3 text-sm ${message.direction === "out" ? "bg-accent/10" : "glass-tile"}`}>
            <p className="text-xs text-muted">
              {message.direction === "out" ? `You, from ${message.from_email}` : message.from_name || message.from_email} ·{" "}
              {age(message.sent_at)}
              {message.direction === "out" && !message.delivered ? " · saved here, not sent by email yet" : ""}
            </p>
            <p className="mt-1 whitespace-pre-wrap">{message.body}</p>
            {message.attachments.length ? (
              <p className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                {message.attachments.map((file) => (
                  <span key={file} className="inline-flex items-center gap-1 rounded-full border border-line px-2 py-0.5">
                    <Paperclip size={12} aria-hidden /> {file}
                  </span>
                ))}
              </p>
            ) : null}
          </li>
        ))}
      </ol>

      <section aria-label="Team notes" className="space-y-2 rounded-2xl border border-dashed border-line p-3">
        <h3 className="text-sm font-medium">Internal notes (the customer never sees these)</h3>
        {(thread.notes ?? []).length ? (
          <ul className="space-y-1.5">
            {(thread.notes ?? []).map((item) => (
              <li key={item.id} className="text-sm">
                <span className="text-xs text-muted">
                  {item.author ?? "Someone"} · {age(item.created_at)}
                </span>
                <p className="whitespace-pre-wrap">{item.body}</p>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-xs text-muted">No notes yet.</p>
        )}
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (note.trim()) addNote();
          }}
        >
          <textarea
            aria-label="Internal note"
            className="min-w-[12rem] flex-1 rounded-2xl border border-line bg-transparent p-2 text-sm"
            rows={2}
            value={note}
            onChange={(event) => setNote(event.target.value)}
            placeholder="Add a note for your team"
          />
          <Button type="submit" size="sm" variant="outline" disabled={busy || !note.trim()}>
            Add note
          </Button>
        </form>
      </section>
      <TaskPanel
        tasks={thread.tasks ?? []}
        members={members}
        busy={busy}
        onConfirm={(id, fields) => act(`/v1/mail/tasks/${id}/confirm`, fields, "Task confirmed")}
        onDismiss={(id) => act(`/v1/mail/tasks/${id}/dismiss`, {}, "Suggestion dismissed")}
        onComplete={(id) => act(`/v1/mail/tasks/${id}/complete`, {}, "Task completed")}
        onAdd={(fields) => act("tasks", fields, "Task added")}
      />
      <details className="text-sm">
        <summary className="cursor-pointer font-medium">History ({(thread.events ?? []).length})</summary>
        <ul className="mt-1 space-y-0.5">
          {(thread.events ?? []).map((item) => (
            <li key={item.id}>
              <span className="text-xs text-muted">{age(item.created_at)} · </span>
              {item.detail}
              <span className="text-xs text-muted"> · {item.actor ?? "Contact"}</span>
            </li>
          ))}
        </ul>
      </details>

      {error ? (
        <p role="alert" className="text-sm">
          {error}
        </p>
      ) : null}
      {thread.account_provider === "webhook" ? (
        <p className="rounded-2xl border border-line px-4 py-3 text-sm">
          This inbox only receives mail.{" "}
          <a
            className="min-h-10 font-medium text-accent underline"
            href={`mailto:${thread.contact_email}?subject=${encodeURIComponent(`Re: ${thread.subject.replace(/^(re:\s*)+/i, "")}`)}`}
          >
            Reply in your mail app
          </a>
          . Notes, assigning and reminders still work here.
        </p>
      ) : (
        <form
          className="space-y-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (draft.trim()) send();
          }}
        >
          <QuickReplies thread={thread} myName={myName} draft={draft} onInsert={setDraft} onNotice={onChanged} />
          <label className="block text-sm">
            Reply from {thread.account_address}
            <textarea
              className="mt-1 w-full rounded-2xl border border-line bg-transparent p-3 text-sm"
              rows={4}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder={`Write to ${thread.contact_name || thread.contact_email}`}
            />
          </label>
          <div className="flex flex-wrap items-center gap-2">
            <Button type="submit" disabled={busy || !draft.trim()}>
              {gmail ? "Send reply" : "Save reply"}
            </Button>
            <label className="flex items-center gap-1.5 text-sm">
              Remind me
              <select
                aria-label="Remind me"
                className="rounded-xl border border-line bg-transparent px-2 py-1 text-sm"
                value={remind}
                onChange={(event) => setRemind(event.target.value)}
              >
                <option value="3">in 3 days</option>
                <option value="7">in 1 week</option>
                <option value="">never</option>
              </select>
            </label>
            {thread.status === "waiting" && thread.follow_up_draft ? (
              <Button type="button" size="sm" variant="outline" onClick={() => setDraft(thread.follow_up_draft ?? "")}>
                Use suggested follow-up
              </Button>
            ) : null}
            {thread.account_provider === "sample" ? (
              <Button
                type="button"
                size="sm"
                variant="ghost"
                disabled={busy}
                onClick={() =>
                  act("simulate-reply", { body: "Thanks! Can you confirm the time? We need it by Friday." }, "Sample customer replied")
                }
              >
                Simulate customer reply
              </Button>
            ) : null}
          </div>
        </form>
      )}
    </div>
  );
}

function BackButton({ onBack }: { onBack: () => void }) {
  return (
    <Button variant="ghost" size="sm" className="self-start lg:hidden" onClick={onBack}>
      <ArrowLeft size={14} aria-hidden /> Back to list
    </Button>
  );
}

function readable(reason: unknown): string {
  const text = reason instanceof Error ? reason.message : "";
  try {
    const parsed = JSON.parse(text) as { detail?: string };
    if (parsed.detail) return parsed.detail;
  } catch {
    // not JSON; fall through
  }
  return text || "That did not work. Nothing was changed.";
}
