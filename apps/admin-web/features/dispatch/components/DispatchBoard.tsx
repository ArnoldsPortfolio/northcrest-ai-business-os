"use client";

import { PageHeader } from "@/components/page-header";
import { ErrorState } from "@/components/states";
import { Skeleton } from "@/components/ui/skeleton";
import { usePorts } from "@/lib/ports";
import { useCallback, useEffect, useRef, useState } from "react";
import { dayKeyInZone } from "../clock";
import { type DragRef, movedTimes } from "../move";
import { coversDay, dayInQuarter, statusWord } from "../place";
import { daysFor, shiftAnchor } from "../range";
import type { DispatchBoard as Board, CalendarTab, CalendarView, GoalItem, JobItem, MeetingItem } from "../types";
import { TasksList } from "./TasksList";
import { CalendarChrome } from "./calendar-chrome";
import { type Editor, EditorSheet } from "./editor-sheet";
import { MonthGrid } from "./month-grid";
import { QuarterStrip } from "./quarter-strip";
import { type TimedEntry, WeekGrid, WeekMarks } from "./week-grid";

import { type EntryKind, KIND_LABEL, dotClass } from "../tone";

const FALLBACK_ZONE = "America/Los_Angeles";

export function DispatchBoard() {
  const { dispatch } = usePorts();
  const [view, setView] = useState<CalendarView>("week");
  const [anchor, setAnchor] = useState(() => dayKeyInZone(new Date().toISOString(), FALLBACK_ZONE));
  const [tab, setTab] = useState<CalendarTab | null>(null);
  const [board, setBoard] = useState<Board | null>(null);
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(true);
  const [editor, setEditor] = useState<Editor | null>(null);
  const [notice, setNotice] = useState("");
  const [flash, setFlash] = useState<{ text: string; undo?: () => Promise<void> } | null>(null);
  const moved = useRef(false);

  useEffect(() => {
    // A phone shows one day at a time: seven columns do not fit a thumb.
    if (window.matchMedia("(max-width: 639px)").matches) setView("day");
  }, []);

  useEffect(() => {
    if (!flash) return;
    const timer = setTimeout(() => setFlash(null), 10000);
    return () => clearTimeout(timer);
  }, [flash]);

  const reload = useCallback(() => {
    setLoading(true);
    setError(false);
    dispatch
      .loadBoard({ anchor, view })
      .then(setBoard)
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }, [dispatch, anchor, view]);

  useEffect(() => {
    reload();
  }, [reload]);

  useEffect(() => {
    if (!board || moved.current) return;
    const today = dayKeyInZone(new Date().toISOString(), board.timezone);
    if (today !== anchor) setAnchor(today);
  }, [board, anchor]);

  function go(next: string) {
    moved.current = true;
    setAnchor(next);
  }

  async function dropEntry(ref: DragRef, day: string, minutes: number | null) {
    if (!board) return;
    setNotice("");
    try {
      let undo: () => Promise<void>;
      let title: string;
      let next: { startsAt: string; endsAt: string };
      if (ref.kind === "meeting") {
        const meeting = board.meetings.find((item) => item.id === ref.id);
        if (!meeting) return;
        title = meeting.title;
        next = movedTimes(meeting.startsAt, meeting.endsAt, day, minutes, board.timezone);
        const base = { title: meeting.title, notes: meeting.notes, location: meeting.location };
        await dispatch.updateMeeting(meeting.id, { ...base, ...next });
        undo = () =>
          dispatch.updateMeeting(meeting.id, { ...base, startsAt: meeting.startsAt, endsAt: meeting.endsAt }).then(() => undefined);
      } else {
        const job = board.jobs.find((item) => item.id === ref.id);
        if (!job) return;
        title = job.title;
        next = movedTimes(job.startsAt, job.endsAt, day, minutes, board.timezone);
        await dispatch.moveJob(job.id, next.startsAt, next.endsAt);
        undo = () => dispatch.moveJob(job.id, job.startsAt, job.endsAt).then(() => undefined);
      }
      setFlash({
        text: `Moved ${title} to ${new Date(next.startsAt).toLocaleString("en-US", { timeZone: board.timezone, weekday: "short", hour: "numeric", minute: "2-digit" })}.`,
        undo: async () => {
          try {
            await undo();
            setFlash({ text: `Put ${title} back.` });
            reload();
          } catch {
            setNotice("That could not be undone. Move it again by hand.");
          }
        },
      });
      reload();
    } catch (caught) {
      setNotice(caught instanceof Error ? caught.message : "That did not move");
    }
  }

  if (!board && loading) return <Skeleton className="h-[70vh] rounded-3xl" />;
  if (!board) return <ErrorState what="Dispatch" onRetry={reload} />;

  const tabNow = tab && board.tabs.tabs.includes(tab) ? tab : board.tabs.defaultTab;

  const zone = board.timezone;
  const today = dayKeyInZone(new Date().toISOString(), zone);
  const days = daysFor(anchor, view);
  const activeGoals = tabNow === "goals" || tabNow === "all" ? board.goals : [];

  return (
    <div>
      <PageHeader title="Calendar" hint="Visits, events and goals. Click a time to add an event. Drag one to move it." />
      <CalendarChrome
        anchor={anchor}
        view={view}
        tabs={board.tabs.tabs}
        tab={tabNow}
        canManage={board.canManage}
        onView={setView}
        onTab={setTab}
        onShift={(direction) => go(shiftAnchor(anchor, view, direction))}
        onToday={() => go(today)}
        onCreate={() => setEditor(newEntry(tabNow, anchor))}
      />
      {tabNow === "goals" ? (
        <QuarterStrip goals={activeGoals} canManage={board.canManage} onOpen={(goal) => setEditor({ kind: "goal", goal })} />
      ) : null}
      {view === "month" ? (
        <MonthGrid
          anchor={anchor}
          days={days}
          today={today}
          goals={activeGoals}
          chipsFor={(day) => chipsFor(day, tabNow, board, zone, setEditor, board.canManage)}
          onOpenDay={(day) => {
            go(day);
            setView("day");
          }}
          onOpenGoal={(goal) => setEditor({ kind: "goal", goal })}
          onDropEntry={board.canManage ? dropEntry : undefined}
          onCreate={board.canManage ? (day) => setEditor(newEntry(tabNow, day)) : undefined}
        />
      ) : null}
      {view === "week" && (tabNow === "goals" || tabNow === "all") ? (
        <WeekMarks days={days} marksFor={(day) => goalMarks(day, days, activeGoals)} />
      ) : null}
      {view === "week" && tabNow !== "goals" ? (
        <WeekGrid
          days={days}
          today={today}
          timeZone={zone}
          entriesFor={(day) => entriesFor(day, tabNow, board, zone, setEditor, board.canManage)}
          onDropEntry={board.canManage ? dropEntry : undefined}
          onCreateAt={board.canManage ? (day, minutes) => setEditor(newEntry(tabNow, day, minutes)) : undefined}
        />
      ) : null}
      {view === "day" && tabNow !== "goals" ? (
        <>
          {entriesFor(anchor, tabNow, board, zone, setEditor, board.canManage).length === 0 ? (
            <p className="mb-2 rounded-2xl border border-dashed border-line px-4 py-3 text-center text-sm text-muted">
              {emptyCopy(tabNow)}
              {board.canManage ? " Click a time to add one." : ""}
            </p>
          ) : null}
          <WeekGrid
            days={[anchor]}
            today={today}
            timeZone={zone}
            entriesFor={(day) => entriesFor(day, tabNow, board, zone, setEditor, board.canManage)}
            onDropEntry={board.canManage ? dropEntry : undefined}
            onCreateAt={board.canManage ? (day, minutes) => setEditor(newEntry(tabNow, day, minutes)) : undefined}
          />
        </>
      ) : null}
      {view === "day" && tabNow === "goals" && activeGoals.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-line px-4 py-8 text-center text-sm text-muted">{emptyCopy(tabNow)}</p>
      ) : null}
      {flash ? (
        <output className="mt-2 flex flex-wrap items-center gap-3 rounded-2xl border border-line px-4 py-2 text-sm text-ink">
          <span>{flash.text}</span>
          {flash.undo ? (
            <button type="button" className="min-h-10 font-medium text-accent underline" onClick={() => void flash.undo?.()}>
              Undo
            </button>
          ) : null}
        </output>
      ) : null}
      {notice ? (
        <p role="alert" className="rounded-2xl border border-line px-4 py-2 text-sm text-ink">
          {notice}
        </p>
      ) : null}
      <Legend />
      <TasksList
        tasks={board.tasks}
        timeZone={zone}
        canManage={board.canManage}
        onDone={(id) => {
          void dispatch.completeTask(id).then(reload);
        }}
        onAdd={(input) => dispatch.createTask(input).then(reload)}
        onChange={(id, input) => dispatch.updateTask(id, input).then(reload)}
        onDelete={(id) => dispatch.deleteTask(id).then(reload)}
      />
      <EditorSheet
        editor={editor}
        timeZone={zone}
        canManage={board.canManage}
        port={dispatch}
        onClose={() => setEditor(null)}
        onSaved={() => {
          // A new event must never vanish: show it on a tab that includes it.
          if (editor?.kind === "meeting" && !editor.meeting) {
            if (tabNow !== "all" && board.tabs.tabs.includes("all")) setTab("all");
            setFlash({ text: "Event added." });
          }
          setEditor(null);
          reload();
        }}
      />
    </div>
  );
}

function chipsFor(
  day: string,
  tab: CalendarTab,
  board: Board,
  zone: string,
  open: (editor: Editor) => void,
  canDrag: boolean,
): { id: string; label: string; onOpen: () => void; drag?: DragRef }[] {
  const chips = [
    ...(tab === "jobs" || tab === "all" ? jobChips(day, board, zone, open, canDrag) : []),
    ...(wantsMeetings(tab) ? meetingChips(day, tab, board, zone, open, canDrag) : []),
  ];
  return chips;
}

function jobChips(
  day: string,
  board: Board,
  zone: string,
  open: (editor: Editor) => void,
  canDrag: boolean,
): { id: string; label: string; onOpen: () => void; drag?: DragRef }[] {
  return jobsOn(day, board.jobs, zone).map((job) => ({
    id: job.id,
    label: job.title,
    kind: "job",
    onOpen: () => open({ kind: "job", job }),
    drag: canDrag && isOpenVisit(job) ? { kind: "job", id: job.id } : undefined,
  }));
}

function meetingChips(
  day: string,
  tab: CalendarTab,
  board: Board,
  zone: string,
  open: (editor: Editor) => void,
  canDrag: boolean,
): { id: string; label: string; onOpen: () => void; drag?: DragRef }[] {
  return meetingsOn(day, tabMeetings(board.meetings, tab), zone).map((meeting) => ({
    id: meeting.id,
    label: meeting.calendar === "personal" && tab === "all" ? `${meeting.title} (personal)` : meeting.title,
    kind: meeting.calendar === "personal" ? "personal" : "team",
    onOpen: () => open({ kind: "meeting", meeting, day }),
    drag: canDrag ? { kind: "meeting", id: meeting.id } : undefined,
  }));
}

function entriesFor(
  day: string,
  tab: CalendarTab,
  board: Board,
  zone: string,
  open: (editor: Editor) => void,
  canDrag: boolean,
): TimedEntry[] {
  const jobs = tab === "jobs" || tab === "all" ? jobEntries(day, board, zone, open, canDrag) : [];
  const meetings = wantsMeetings(tab) ? meetingEntries(day, tab, board, zone, open, canDrag) : [];
  return [...jobs, ...meetings].sort((a, b) => a.startsAt.localeCompare(b.startsAt));
}

function jobEntries(day: string, board: Board, zone: string, open: (editor: Editor) => void, canDrag: boolean): TimedEntry[] {
  return jobsOn(day, board.jobs, zone).map((job) => ({
    id: job.id,
    title: job.title,
    meta: `${job.technicianName} · ${statusWord(job.status)}`,
    kind: "job",
    startsAt: job.startsAt,
    endsAt: job.endsAt,
    onOpen: () => open({ kind: "job", job }),
    drag: canDrag && isOpenVisit(job) ? { kind: "job", id: job.id } : undefined,
  }));
}

function meetingEntries(
  day: string,
  tab: CalendarTab,
  board: Board,
  zone: string,
  open: (editor: Editor) => void,
  canDrag: boolean,
): TimedEntry[] {
  return meetingsOn(day, tabMeetings(board.meetings, tab), zone).map((meeting) => ({
    id: meeting.id,
    title: meeting.title,
    meta: meeting.location || (meeting.calendar === "personal" ? "Personal" : "Team meeting"),
    kind: meeting.calendar === "personal" ? "personal" : "team",
    startsAt: meeting.startsAt,
    endsAt: meeting.endsAt,
    onOpen: () => open({ kind: "meeting", meeting, day }),
    drag: canDrag ? { kind: "meeting", id: meeting.id } : undefined,
  }));
}

function wantsMeetings(tab: CalendarTab): boolean {
  return tab === "meetings" || tab === "personal" || tab === "all";
}

function tabMeetings(meetings: MeetingItem[], tab: CalendarTab): MeetingItem[] {
  if (tab === "all") return meetings;
  return meetings.filter((meeting) => meeting.calendar === (tab === "personal" ? "personal" : "team"));
}

function newEntry(tab: CalendarTab, day: string, minutes?: number): Editor {
  if (tab === "goals") return { kind: "goal", goal: null };
  const startTime =
    minutes === undefined ? undefined : `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
  return { kind: "meeting", meeting: null, day, startTime, calendar: tab === "personal" ? "personal" : "team" };
}

function isOpenVisit(job: JobItem): boolean {
  return job.status === "booked" || job.status === "held";
}

function goalMarks(day: string, days: string[], goals: GoalItem[]): { id: string; label: string }[] {
  return goals
    .filter((goal) => dayInQuarter(day, goal.year, goal.quarter))
    .filter((goal) => days.find((item) => dayInQuarter(item, goal.year, goal.quarter)) === day)
    .map((goal) => ({ id: goal.id, label: goal.title }));
}

function jobsOn(day: string, jobs: JobItem[], zone: string): JobItem[] {
  return jobs.filter((job) => coversDay(job.startsAt, job.endsAt, day, zone));
}

function meetingsOn(day: string, meetings: MeetingItem[], zone: string): MeetingItem[] {
  return meetings.filter((meeting) => coversDay(meeting.startsAt, meeting.endsAt, day, zone));
}

function emptyCopy(tab: CalendarTab): string {
  if (tab === "jobs") return "No technician visits on this day.";
  if (tab === "meetings") return "No team meetings on this day.";
  if (tab === "personal") return "Nothing personal on this day.";
  if (tab === "all") return "Nothing on the calendar this day.";
  return "No quarterly goal covers this day.";
}

const LEGEND: EntryKind[] = ["job", "team", "personal", "goal"];

function Legend() {
  return (
    <ul aria-label="Colors" className="my-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
      {LEGEND.map((kind) => (
        <li key={kind} className="flex items-center gap-1.5">
          <span aria-hidden className={`h-2.5 w-2.5 rounded-full ${dotClass(kind)}`} />
          {KIND_LABEL[kind]}
        </li>
      ))}
    </ul>
  );
}
