import { Button } from "@/components/ui/button";
import { Sheet, SheetContent } from "@/components/ui/sheet";
import { useState } from "react";
import { isoToLocalInput, zonedInputToIso } from "../clock";
import { quarterLabel, statusWord } from "../place";
import type { DispatchPort } from "../ports";
import type { GoalInput, GoalItem, GoalStatus, JobItem, MeetingCalendar, MeetingInput, MeetingItem } from "../types";
import { DeleteRow, MoveRow } from "./entry-actions";

const CATEGORIES = ["Meeting", "Call", "Site visit", "Follow-up", "Personal", "Other"];

/** The hour after a start time such as 09:00, kept inside the same day. */
export function plusHour(time: string): string {
  const [hour = "9", minute = "00"] = time.split(":");
  return `${String(Math.min(Number(hour) + 1, 23)).padStart(2, "0")}:${minute}`;
}

const FIELD = "mt-1 w-full rounded-xl border border-line glass-card px-3 py-2 text-sm";

export type Editor =
  | { kind: "meeting"; meeting: MeetingItem | null; day: string; calendar?: MeetingCalendar; startTime?: string }
  | { kind: "goal"; goal: GoalItem | null }
  | { kind: "job"; job: JobItem };

export function EditorSheet({
  editor,
  timeZone,
  canManage,
  port,
  onClose,
  onSaved,
}: {
  editor: Editor | null;
  timeZone: string;
  canManage: boolean;
  port: DispatchPort;
  onClose: () => void;
  onSaved: () => void;
}) {
  const title = sheetTitle(editor);
  return (
    <Sheet
      open={editor !== null}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      {editor ? (
        <SheetContent title={title} overlay={false}>
          {editor.kind === "job" ? (
            <JobDetail job={editor.job} timeZone={timeZone} canManage={canManage} port={port} onSaved={onSaved} />
          ) : null}
          {editor.kind === "meeting" ? (
            <MeetingForm
              meeting={editor.meeting}
              day={editor.day}
              startTime={editor.startTime}
              startCalendar={editor.calendar ?? "team"}
              timeZone={timeZone}
              canManage={canManage}
              port={port}
              onSaved={onSaved}
            />
          ) : null}
          {editor.kind === "goal" ? <GoalForm goal={editor.goal} canManage={canManage} port={port} onSaved={onSaved} /> : null}
        </SheetContent>
      ) : null}
    </Sheet>
  );
}

function sheetTitle(editor: Editor | null): string {
  if (!editor) return "Dispatch";
  if (editor.kind === "job") return "Technician job";
  if (editor.kind === "goal") return editor.goal ? "Edit goal" : "New goal";
  if (editor.meeting) return editor.meeting.calendar === "personal" ? "Edit personal entry" : "Edit meeting";
  return editor.calendar === "personal" ? "New personal entry" : "New meeting";
}

function JobDetail({
  job,
  timeZone,
  canManage,
  port,
  onSaved,
}: {
  job: JobItem;
  timeZone: string;
  canManage: boolean;
  port: DispatchPort;
  onSaved: () => void;
}) {
  const open = job.status === "booked" || job.status === "held";
  return (
    <>
      <JobFacts job={job} timeZone={timeZone} />
      {canManage && open ? (
        <>
          <MoveRow
            startsAt={job.startsAt}
            endsAt={job.endsAt}
            timeZone={timeZone}
            onMove={async (startsAt, endsAt) => {
              await port.moveJob(job.id, startsAt, endsAt);
              onSaved();
            }}
          />
          <DeleteRow
            label="Cancel this visit"
            asking="Cancel this visit? It comes off the calendar."
            onRemove={async () => {
              await port.cancelJob(job.id);
              onSaved();
            }}
          />
        </>
      ) : null}
    </>
  );
}

function JobFacts({ job, timeZone }: { job: JobItem; timeZone: string }) {
  const when = `${isoToLocalInput(job.startsAt, timeZone).replace("T", " ")} – ${isoToLocalInput(job.endsAt, timeZone).slice(11)}`;
  return (
    <dl className="space-y-3 text-sm">
      <div>
        <dt className="text-xs text-muted">Visit</dt>
        <dd>{job.title}</dd>
      </div>
      <div>
        <dt className="text-xs text-muted">Technician</dt>
        <dd>{job.technicianName}</dd>
      </div>
      <div>
        <dt className="text-xs text-muted">When</dt>
        <dd>{when}</dd>
      </div>
      <div>
        <dt className="text-xs text-muted">Status</dt>
        <dd>
          {statusWord(job.status)}
          {job.priority ? ` · ${statusWord(job.priority)}` : ""}
        </dd>
      </div>
    </dl>
  );
}

function MeetingForm({
  meeting,
  day,
  startTime,
  startCalendar,
  timeZone,
  canManage,
  port,
  onSaved,
}: {
  meeting: MeetingItem | null;
  day: string;
  startTime?: string;
  startCalendar: MeetingCalendar;
  timeZone: string;
  canManage: boolean;
  port: DispatchPort;
  onSaved: () => void;
}) {
  const [title, setTitle] = useState(meeting?.title ?? "");
  const [location, setLocation] = useState(meeting?.location ?? "");
  const [notes, setNotes] = useState(meeting?.notes ?? "");
  const [starts, setStarts] = useState(meeting ? isoToLocalInput(meeting.startsAt, timeZone) : `${day}T${startTime ?? "09:00"}`);
  const [ends, setEnds] = useState(meeting ? isoToLocalInput(meeting.endsAt, timeZone) : `${day}T${plusHour(startTime ?? "09:00")}`);
  const [calendar, setCalendar] = useState<MeetingCalendar>(meeting?.calendar ?? startCalendar);
  const [category, setCategory] = useState(meeting?.category ?? "");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!canManage) return;
    if (!title.trim()) {
      setError("A title is required");
      return;
    }
    if (ends <= starts) {
      setError("The meeting must end after it starts");
      return;
    }
    const input: MeetingInput = {
      title: title.trim(),
      location: location.trim(),
      notes: notes.trim(),
      startsAt: zonedInputToIso(starts, timeZone),
      endsAt: zonedInputToIso(ends, timeZone),
      calendar,
      category,
    };
    setPending(true);
    setError("");
    try {
      if (meeting) await port.updateMeeting(meeting.id, input);
      else await port.createMeeting(input);
      onSaved();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The meeting could not be saved");
      setPending(false);
    }
  }

  if (!canManage && meeting) return <MeetingRead meeting={meeting} timeZone={timeZone} />;

  return (
    <>
      <form onSubmit={submit} className="space-y-3">
        <label className="block text-sm">
          Title
          <input className={FIELD} value={title} onChange={(event) => setTitle(event.target.value)} required />
        </label>
        <label className="block text-sm">
          Calendar
          <select className={FIELD} value={calendar} onChange={(event) => setCalendar(event.target.value as MeetingCalendar)}>
            <option value="team">Team (everyone sees it)</option>
            <option value="personal">Personal (only you)</option>
          </select>
        </label>
        <label className="block text-sm">
          Category
          <select className={FIELD} value={category} onChange={(event) => setCategory(event.target.value)}>
            <option value="">None</option>
            {CATEGORIES.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
        <label className="block text-sm">
          Starts
          <input className={FIELD} type="datetime-local" value={starts} onChange={(event) => setStarts(event.target.value)} required />
        </label>
        <label className="block text-sm">
          Ends
          <input className={FIELD} type="datetime-local" value={ends} onChange={(event) => setEnds(event.target.value)} required />
        </label>
        <label className="block text-sm">
          Location
          <input className={FIELD} value={location} onChange={(event) => setLocation(event.target.value)} />
        </label>
        <label className="block text-sm">
          Notes
          <textarea className={FIELD} rows={3} value={notes} onChange={(event) => setNotes(event.target.value)} />
        </label>
        {error ? <p className="text-sm text-ink">{error}</p> : null}
        <Button type="submit" disabled={pending}>
          {pending ? "Saving" : "Save meeting"}
        </Button>
      </form>
      {meeting ? (
        <>
          <MoveRow
            startsAt={meeting.startsAt}
            endsAt={meeting.endsAt}
            timeZone={timeZone}
            onMove={async (startsAt, endsAt) => {
              await port.updateMeeting(meeting.id, {
                title: meeting.title,
                notes: meeting.notes,
                location: meeting.location,
                startsAt,
                endsAt,
              });
              onSaved();
            }}
          />
          <DeleteRow
            label="Delete this meeting"
            asking="Delete this meeting? This cannot be undone."
            onRemove={async () => {
              await port.deleteMeeting(meeting.id);
              onSaved();
            }}
          />
        </>
      ) : null}
    </>
  );
}

function MeetingRead({ meeting, timeZone }: { meeting: MeetingItem; timeZone: string }) {
  return (
    <dl className="space-y-3 text-sm">
      <div>
        <dt className="text-xs text-muted">When</dt>
        <dd>
          {isoToLocalInput(meeting.startsAt, timeZone).replace("T", " ")} – {isoToLocalInput(meeting.endsAt, timeZone).slice(11)}
        </dd>
      </div>
      {meeting.category ? (
        <div>
          <dt className="text-xs text-muted">Category</dt>
          <dd>{meeting.category}</dd>
        </div>
      ) : null}
      {meeting.location ? (
        <div>
          <dt className="text-xs text-muted">Location</dt>
          <dd>{meeting.location}</dd>
        </div>
      ) : null}
      {meeting.notes ? (
        <div>
          <dt className="text-xs text-muted">Notes</dt>
          <dd>{meeting.notes}</dd>
        </div>
      ) : null}
    </dl>
  );
}

function GoalForm({
  goal,
  canManage,
  port,
  onSaved,
}: {
  goal: GoalItem | null;
  canManage: boolean;
  port: DispatchPort;
  onSaved: () => void;
}) {
  const current = new Date().getFullYear();
  const [title, setTitle] = useState(goal?.title ?? "");
  const [detail, setDetail] = useState(goal?.detail ?? "");
  const [year, setYear] = useState(goal?.year ?? current);
  const [quarter, setQuarter] = useState(goal?.quarter ?? 1);
  const [status, setStatus] = useState<GoalStatus>(goal?.status ?? "planned");
  const [progress, setProgress] = useState(goal?.progress ?? 0);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!canManage) return;
    if (!title.trim()) {
      setError("A title is required");
      return;
    }
    const input: GoalInput = { title: title.trim(), detail: detail.trim(), year, quarter, status, progress };
    setPending(true);
    setError("");
    try {
      if (goal) await port.updateGoal(goal.id, input);
      else await port.createGoal(input);
      onSaved();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The goal could not be saved");
      setPending(false);
    }
  }

  if (!canManage) return <GoalRead goal={goal} />;

  return (
    <>
      <form onSubmit={submit} className="space-y-3">
        <label className="block text-sm">
          Title
          <input className={FIELD} value={title} onChange={(event) => setTitle(event.target.value)} required />
        </label>
        <div className="grid grid-cols-2 gap-2">
          <label className="block text-sm">
            Year
            <input
              className={FIELD}
              type="number"
              min={2000}
              max={2100}
              value={year}
              onChange={(event) => setYear(Number(event.target.value))}
            />
          </label>
          <label className="block text-sm">
            Quarter
            <select className={FIELD} value={quarter} onChange={(event) => setQuarter(Number(event.target.value))}>
              {[1, 2, 3, 4].map((item) => (
                <option key={item} value={item}>
                  {quarterLabel(year, item)}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label className="block text-sm">
          Status
          <select className={FIELD} value={status} onChange={(event) => setStatus(event.target.value as GoalStatus)}>
            <option value="planned">Planned</option>
            <option value="on_track">On track</option>
            <option value="at_risk">At risk</option>
            <option value="done">Done</option>
          </select>
        </label>
        <label className="block text-sm">
          Progress ({progress}%)
          <input
            className="mt-2 w-full accent-current"
            type="range"
            min={0}
            max={100}
            value={progress}
            onChange={(event) => setProgress(Number(event.target.value))}
          />
        </label>
        <label className="block text-sm">
          Detail
          <textarea className={FIELD} rows={3} value={detail} onChange={(event) => setDetail(event.target.value)} />
        </label>
        {error ? <p className="text-sm text-ink">{error}</p> : null}
        <Button type="submit" disabled={pending}>
          {pending ? "Saving" : "Save goal"}
        </Button>
      </form>
      {goal ? (
        <DeleteRow
          label="Delete this goal"
          asking="Delete this goal? This cannot be undone."
          onRemove={async () => {
            await port.deleteGoal(goal.id);
            onSaved();
          }}
        />
      ) : null}
    </>
  );
}

function GoalRead({ goal }: { goal: GoalItem | null }) {
  if (!goal) return <p className="text-sm text-muted">Only an owner or a dispatcher can add a goal.</p>;
  return (
    <dl className="space-y-3 text-sm">
      <div>
        <dt className="text-xs text-muted">Quarter</dt>
        <dd>{quarterLabel(goal.year, goal.quarter)}</dd>
      </div>
      <div>
        <dt className="text-xs text-muted">Progress</dt>
        <dd>
          {goal.progress}% · {statusWord(goal.status)}
        </dd>
      </div>
      {goal.detail ? <dd>{goal.detail}</dd> : null}
    </dl>
  );
}
