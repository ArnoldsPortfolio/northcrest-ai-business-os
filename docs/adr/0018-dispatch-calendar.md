# ADR 0018: Dispatch calendar on the desk

Date: 2026-12-13
Status: Accepted — Arnold asked for this calendar on the dispatch desk

## Context

Dispatch listed appointments as a flat list. The desk needs a calendar with three kinds of items: the technicians' scheduled jobs, team meetings, and quarterly goals. The company chooses which of those tabs appear, in what order, and which one opens first.

## Decision

- Technician jobs are the existing `appointments` rows, joined to `technicians` and to `jobs` when `jobs.appointment_id` is set. A job with no visit time stays off the grid.
- `technicians.user_id` links a technician login to that row. A technician session sees only appointments for that link. Owners and dispatchers see every technician on the tenant.
- Team meetings and quarterly goals are new tables. Row-level security is forced on `tenant_id`, the same way as the rest of the system of record. Alembic revision 0005 creates them. It follows `0004_listen_preference`.
- Which tabs appear, their order, and the default tab live in `tenants.config.dispatch_calendar`. The layout is per tenant. The dispatch board is one shared surface, so the people running the company see the same tabs. A missing key shows jobs, then meetings, then goals, and opens on jobs.
- Owners and dispatchers create and edit meetings and goals, and they save the tab layout. Technicians read the tabs the company turned on. Platform admins can read the tenant they are bound to and cannot change the board.
- The grid is custom: day, week, and month, in `apps/admin-web/features/dispatch`. Weeks start on Sunday. Times render in the tenant time zone. The desk is black and white only, and these three item kinds are timed blocks plus a quarter marker, so the grid stays on the existing tokens.

## Options considered

- A tab layout per user. The board would differ between two dispatchers at the same company.
- A calendar library. FullCalendar and react-big-calendar bring their own themes. The custom grid is covered by Vitest.
- Placing a job on `created_at` when it has no appointment. That is not a schedule.

## Consequences

- Existing technician rows whose name matches a technician user are linked by the migration.
- The agent calendar port (holds and bookings for a later Google Calendar or Cal.com adapter) is unchanged. This screen reads the product's own tables.
- Settings on the desk edits this one slice of tenant config and leaves the other keys in place.
- Sales reads the same appointment rows through `DispatchCalendar.appointments`. See [ADR 0038](0038-sales-calendar.md).
