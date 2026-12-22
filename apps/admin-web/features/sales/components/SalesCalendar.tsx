"use client";

import { PageHeader } from "@/components/page-header";
import { EmptyState, ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { type CalendarView, dayKeyInZone, daysFor, rangeLabel, sameMonth, shiftAnchor } from "@/features/dispatch/public";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  type SalesAppointment,
  type SalesCalendarBoard,
  appointmentWhen,
  appointmentsOn,
  calendarQuery,
  customerHref,
  leadHref,
  mapSalesCalendar,
  personLabel,
} from "../calendar";

const FALLBACK_ZONE = "America/Los_Angeles";
const VIEWS: CalendarView[] = ["day", "week", "month"];

export function SalesCalendar() {
  const [view, setView] = useState<CalendarView>("week");
  const [anchor, setAnchor] = useState(() => dayKeyInZone(new Date().toISOString(), FALLBACK_ZONE));
  const [board, setBoard] = useState<SalesCalendarBoard | null>(null);
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(true);
  const moved = useRef(false);

  const reload = useCallback(() => {
    setLoading(true);
    setError(false);
    api<Parameters<typeof mapSalesCalendar>[0]>(calendarQuery(anchor, view))
      .then((body) => setBoard(mapSalesCalendar(body)))
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }, [anchor, view]);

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

  if (!board && loading) return <Skeleton className="h-[70vh] rounded-3xl" />;
  if (!board || error) return <ErrorState what="Sales calendar" onRetry={reload} />;

  const zone = board.timezone;
  const today = dayKeyInZone(new Date().toISOString(), zone);
  const days = daysFor(anchor, view);

  return (
    <div className="space-y-3 pb-40 sm:space-y-4 md:pb-4">
      <PageHeader title="Calendar" hint="Upcoming visits for this company. Times are in the company time zone." />
      <CalendarBar
        anchor={anchor}
        view={view}
        today={today}
        onView={setView}
        onShift={(direction) => go(shiftAnchor(anchor, view, direction))}
        onToday={() => go(today)}
      />
      {view === "month" ? (
        <MonthList
          anchor={anchor}
          days={days}
          today={today}
          appointments={board.appointments}
          timeZone={zone}
          onOpenDay={(day) => {
            go(day);
            setView("day");
          }}
        />
      ) : (
        <Agenda days={view === "day" ? [anchor] : days} appointments={board.appointments} timeZone={zone} />
      )}
    </div>
  );
}

function CalendarBar({
  anchor,
  view,
  today,
  onView,
  onShift,
  onToday,
}: {
  anchor: string;
  view: CalendarView;
  today: string;
  onView: (view: CalendarView) => void;
  onShift: (direction: -1 | 1) => void;
  onToday: () => void;
}) {
  return (
    <div className="flex flex-col gap-2 sm:gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" variant="outline" size="sm" onClick={() => onShift(-1)}>
          Previous
        </Button>
        <Button type="button" variant="outline" size="sm" onClick={onToday}>
          Today
        </Button>
        <Button type="button" variant="outline" size="sm" onClick={() => onShift(1)}>
          Next
        </Button>
        <p className="text-sm font-medium">{rangeLabel(anchor, view)}</p>
      </div>
      <div role="tablist" aria-label="Calendar range" className="glass-tile inline-flex w-fit rounded-full p-1">
        {VIEWS.map((item) => (
          <button
            key={item}
            type="button"
            role="tab"
            aria-selected={view === item}
            className={cn("rounded-full px-3 py-1 text-sm", view === item ? "bg-accent text-white" : "text-muted")}
            onClick={() => onView(item)}
          >
            {item[0].toUpperCase() + item.slice(1)}
          </button>
        ))}
      </div>
      <p className="sr-only">Today is {today}</p>
    </div>
  );
}

function Agenda({ days, appointments, timeZone }: { days: string[]; appointments: SalesAppointment[]; timeZone: string }) {
  const groups = days.map((day) => ({ day, items: appointmentsOn(day, appointments, timeZone) })).filter((group) => group.items.length > 0);
  if (groups.length === 0) {
    return <EmptyState title="No appointments in this range" hint="Booked visits show up here and on Dispatch." />;
  }
  return (
    <div className="space-y-4">
      {groups.map((group) => (
        <section key={group.day} className="space-y-2">
          <h2 className="text-sm font-medium text-muted">{rangeLabel(group.day, "day")}</h2>
          <ul className="space-y-2">
            {group.items.map((item) => (
              <li key={item.id}>
                <AppointmentCard item={item} timeZone={timeZone} />
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function MonthList({
  anchor,
  days,
  today,
  appointments,
  timeZone,
  onOpenDay,
}: {
  anchor: string;
  days: string[];
  today: string;
  appointments: SalesAppointment[];
  timeZone: string;
  onOpenDay: (day: string) => void;
}) {
  return (
    <div className="grid grid-cols-7 gap-1">
      {days.map((day) => {
        const items = appointmentsOn(day, appointments, timeZone);
        return (
          <button
            key={day}
            type="button"
            onClick={() => onOpenDay(day)}
            className={cn(
              "min-h-16 rounded-2xl border border-line p-1 text-left sm:min-h-24 sm:p-2",
              sameMonth(day, anchor) ? "bg-transparent" : "opacity-50",
              day === today ? "border-accent" : "",
            )}
          >
            <span className="text-xs font-medium">{Number(day.slice(-2))}</span>
            <span className="mt-1 block truncate text-[10px] text-muted sm:text-xs">
              {items.length === 0 ? "" : `${items.length} visit${items.length === 1 ? "" : "s"}`}
            </span>
          </button>
        );
      })}
    </div>
  );
}

function AppointmentCard({ item, timeZone }: { item: SalesAppointment; timeZone: string }) {
  return (
    <article className="rounded-3xl border border-line glass-card p-3 sm:p-4">
      <p className="font-medium">{personLabel(item)}</p>
      <p className="text-sm text-muted">{appointmentWhen(item, timeZone)}</p>
      <p className="mt-1 text-sm">
        {item.jobType}
        {item.technicianName ? ` · ${item.technicianName}` : ""}
      </p>
      <div className="mt-2 flex flex-wrap gap-3 text-sm sm:mt-3">
        {item.leadId ? (
          <Link href={leadHref(item.leadId)} className="text-accent">
            Open lead
          </Link>
        ) : null}
        {item.contactId ? (
          <Link href={customerHref(item.contactId)} className="text-accent">
            Open customer
          </Link>
        ) : null}
      </div>
    </article>
  );
}
