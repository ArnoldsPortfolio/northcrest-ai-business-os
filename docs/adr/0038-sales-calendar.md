# ADR 0038: Sales calendar reads Dispatch appointments

Date: 2026-12-22
Status: Accepted — Arnold asked for a calendar on the Sales tab

## Context

The phone receptionist will store bookings in this CRM. The owner wants those visits on Sales as well as on Dispatch. A second calendar table would drift. Sales today is for the owner and the dispatcher (`SalesAccess`). Dispatch already reads `appointments` for the company calendar ([ADR 0018](0018-dispatch-calendar.md)).

## Decision

- Sales adds a Calendar tab. It lists technician visits: customer or lead name, time in the company time zone, job type, and technician when those are recorded.
- `GET /v1/sales/calendar` checks `SalesAccess`, then calls `DispatchCalendar.appointments`. That method reads the same `DispatchCalendarStore.jobs` query Dispatch uses. There is no second table and no copied rows.
- The desk Sales screen imports timezone and range helpers from `features/dispatch/public.ts`. It does not open Dispatch internals.
- A visit links to `/sales?lead=` when a lead exists for that contact, and to `/customers?contact=` when a contact is on the appointment. Those pages already exist; they now honor the query.
- Roles stay as they are. A technician can still read Dispatch and still cannot open Sales. An admin and a platform admin still cannot open Sales. This change does not widen those roles.

## Options considered

- Call `GET /v1/dispatch/calendar` from Sales. That payload also carries meetings, goals, and tasks, and it is gated as the calendar feature rather than Sales.
- Copy appointments into a sales table. Two sources of truth.

## Consequences

- Job rows on Dispatch now also carry contact, lead, and job type. The Dispatch grid still keys off the same appointment id.
- No migration. The join uses existing `appointments`, `contacts`, `leads`, `jobs`, and `technicians` rows.
