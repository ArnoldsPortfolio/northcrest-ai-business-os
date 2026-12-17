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
import { CalendarChrome } from "./calendar-chrome";
import { DayAgenda } from "./day-agenda";
import { type Editor, EditorSheet } from "./editor-sheet";
import { MonthGrid } from "./month-grid";
import { QuarterStrip } from "./quarter-strip";
import { TasksList } from "./TasksList";
import { type TimedEntry, WeekGrid, WeekMarks } from "./week-grid";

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
  const moved = useRef(false);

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
      if (ref.kind === "meeting") {
        const meeting = board.meetings.find((item) => item.id === ref.id);
        if (!meeting) return;
        const next = movedTimes(meeting.startsAt, meeting.endsAt, day, minutes, board.timezone);
        await dispatch.updateMeeting(meeting.id, { title: meeting.title, notes: meeting.notes, location: meeting.location, ...next });
      } else {
        const job = board.jobs.find((item) => item.id === ref.id);
        if (!job) return;
        const next = movedTimes(job.startsAt, job.endsAt, day, minutes, board.timezone);
        await dispatch.moveJob(job.id, next.startsAt, next.endsAt);
      }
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
  const activeGoals = tabNow === "goals" ? board.goals : [];

  return (
    <div>
      <PageHeader title="Calendar" hint="Technician visits, team meetings, and the quarter." />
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
        onCreate={() => setEditor(tabNow === "goals" ? { kind: "goal", goal: null } : { kind: "meeting", meeting: null, day: anchor })}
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
        />
      ) : null}
      {view === "week" && tabNow === "goals" ? <WeekMarks days={days} marksFor={(day) => goalMarks(day, days, activeGoals)} /> : null}
      {view === "week" && tabNow !== "goals" ? (
        <WeekGrid
          days={days}
          today={today}
          timeZone={zone}
          entriesFor={(day) => entriesFor(day, tabNow, board, zone, setEditor, board.canManage)}
          onDropEntry={board.canManage ? dropEntry : undefined}
        />
      ) : null}
      {view === "day" && tabNow !== "goals" ? (
        <DayAgenda
          day={anchor}
          timeZone={zone}
          entries={entriesFor(anchor, tabNow, board, zone, setEditor, board.canManage)}
          empty={emptyCopy(tabNow)}
        />
      ) : null}
      {view === "day" && tabNow === "goals" && activeGoals.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-line px-4 py-8 text-center text-sm text-muted">{emptyCopy(tabNow)}</p>
      ) : null}
      {notice ? (
        <p role="alert" className="rounded-2xl border border-line px-4 py-2 text-sm text-ink">
          {notice}
        </p>
      ) : null}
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
  if (tab === "jobs") {
    return jobsOn(day, board.jobs, zone).map((job) => ({
      id: job.id,
      label: job.title,
      onOpen: () => open({ kind: "job", job }),
      drag: canDrag && isOpenVisit(job) ? { kind: "job", id: job.id } : undefined,
    }));
  }
  if (tab === "meetings") {
    return meetingsOn(day, board.meetings, zone).map((meeting) => ({
      id: meeting.id,
      label: meeting.title,
      onOpen: () => open({ kind: "meeting", meeting, day }),
      drag: canDrag ? { kind: "meeting", id: meeting.id } : undefined,
    }));
  }
  return [];
}

function entriesFor(
  day: string,
  tab: CalendarTab,
  board: Board,
  zone: string,
  open: (editor: Editor) => void,
  canDrag: boolean,
): TimedEntry[] {
  if (tab === "jobs") {
    return jobsOn(day, board.jobs, zone).map((job) => ({
      id: job.id,
      title: job.title,
      meta: `${job.technicianName} · ${statusWord(job.status)}`,
      startsAt: job.startsAt,
      endsAt: job.endsAt,
      onOpen: () => open({ kind: "job", job }),
      drag: canDrag && isOpenVisit(job) ? { kind: "job", id: job.id } : undefined,
    }));
  }
  if (tab !== "meetings") return [];
  return meetingsOn(day, board.meetings, zone).map((meeting) => ({
    id: meeting.id,
    title: meeting.title,
    meta: meeting.location || "Team meeting",
    startsAt: meeting.startsAt,
    endsAt: meeting.endsAt,
    onOpen: () => open({ kind: "meeting", meeting, day }),
    drag: canDrag ? { kind: "meeting", id: meeting.id } : undefined,
  }));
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
  return "No quarterly goal covers this day.";
}
