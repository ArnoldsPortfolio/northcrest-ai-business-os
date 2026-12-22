import { describe, expect, it } from "vitest";
import { appointmentWhen, appointmentsOn, calendarQuery, customerHref, leadHref, mapSalesCalendar, personLabel } from "../calendar";

const visit = {
  id: "appt-1",
  starts_at: "2026-12-13T17:00:00.000Z",
  ends_at: "2026-12-13T19:00:00.000Z",
  status: "booked",
  contact_id: "c-morgan",
  contact_name: "Morgan Ellis",
  lead_id: "lead-morgan",
  job_type: "AC not cooling",
  technician_name: "Riley Brooks",
};

describe("sales calendar", () => {
  it("maps the API visit and places a Los Angeles morning on that day", () => {
    const board = mapSalesCalendar({
      timezone: "America/Los_Angeles",
      anchor: "2026-12-13",
      view: "week",
      appointments: [visit],
    });
    expect(board.appointments[0]?.jobType).toBe("AC not cooling");
    expect(appointmentsOn("2026-12-13", board.appointments, board.timezone)).toHaveLength(1);
    expect(appointmentsOn("2026-12-14", board.appointments, board.timezone)).toHaveLength(0);
    expect(appointmentWhen(board.appointments[0], board.timezone)).toBe("9:00 AM – 11:00 AM");
  });

  it("links a visit to the lead and the customer, and names a visit with no contact", () => {
    expect(leadHref("lead-morgan")).toBe("/sales?lead=lead-morgan");
    expect(customerHref("c-morgan")).toBe("/customers?contact=c-morgan");
    expect(
      personLabel(mapSalesCalendar({ timezone: "UTC", anchor: "2026-12-13", view: "day", appointments: [visit] }).appointments[0]),
    ).toBe("Morgan Ellis");
    expect(
      personLabel({
        id: "appt-2",
        startsAt: visit.starts_at,
        endsAt: visit.ends_at,
        status: "booked",
        contactId: null,
        contactName: "",
        leadId: null,
        jobType: "Appointment",
        technicianName: "",
      }),
    ).toBe("No customer on this visit");
  });

  it("asks the sales calendar route for the same window the desk is showing", () => {
    expect(calendarQuery("2026-12-13", "week")).toBe("/v1/sales/calendar?anchor=2026-12-13&view=week");
  });
});
