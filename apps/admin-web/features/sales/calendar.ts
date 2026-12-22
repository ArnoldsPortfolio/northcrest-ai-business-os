import { type CalendarView, clockLabel, coversDay } from "@/features/dispatch/public";

export type { CalendarView };

export type SalesAppointment = {
  id: string;
  startsAt: string;
  endsAt: string;
  status: string;
  contactId: string | null;
  contactName: string;
  leadId: string | null;
  jobType: string;
  technicianName: string;
};

export type SalesCalendarBoard = {
  timezone: string;
  anchor: string;
  view: CalendarView;
  appointments: SalesAppointment[];
};

type AppointmentDto = {
  id: string;
  starts_at: string;
  ends_at: string;
  status: string;
  contact_id: string | null;
  contact_name: string;
  lead_id: string | null;
  job_type: string;
  technician_name: string;
};

type BoardDto = {
  timezone: string;
  anchor: string;
  view: CalendarView;
  appointments: AppointmentDto[];
};

export function mapSalesCalendar(body: BoardDto): SalesCalendarBoard {
  return {
    timezone: body.timezone,
    anchor: body.anchor,
    view: body.view,
    appointments: body.appointments.map(mapAppointment),
  };
}

export function appointmentsOn(day: string, appointments: SalesAppointment[], timeZone: string): SalesAppointment[] {
  return appointments.filter((item) => coversDay(item.startsAt, item.endsAt, day, timeZone));
}

export function appointmentWhen(item: SalesAppointment, timeZone: string): string {
  return `${clockLabel(item.startsAt, timeZone)} – ${clockLabel(item.endsAt, timeZone)}`;
}

export function personLabel(item: SalesAppointment): string {
  return item.contactName || "No customer on this visit";
}

export function leadHref(leadId: string): string {
  return `/sales?lead=${encodeURIComponent(leadId)}`;
}

export function customerHref(contactId: string): string {
  return `/customers?contact=${encodeURIComponent(contactId)}`;
}

export function calendarQuery(anchor: string, view: CalendarView): string {
  const params = new URLSearchParams({ anchor, view });
  return `/v1/sales/calendar?${params}`;
}

function mapAppointment(row: AppointmentDto): SalesAppointment {
  return {
    id: row.id,
    startsAt: row.starts_at,
    endsAt: row.ends_at,
    status: row.status,
    contactId: row.contact_id,
    contactName: row.contact_name,
    leadId: row.lead_id,
    jobType: row.job_type || "Appointment",
    technicianName: row.technician_name,
  };
}
