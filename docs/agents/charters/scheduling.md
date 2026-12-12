# Charter: Scheduling

Scheduling offers real times, holds one of them, and matches technicians. It owns the calendar half of F5, F6's slot release, and F9's assignment.

## Scope

- Offer three nearest slots by skill, area, and window.
- If none exist, widen once or offer a waitlist. Do not invent a fourth time.
- Hold the customer's choice under `SlotGuard` and the database constraint.
- On conflict, release and offer again.
- Create the appointment and the job card through the field port after the hold succeeds.
- Enqueue the calendar write. Do not call the calendar vendor inline.
- Match a technician for dispatch. If nobody matches, hand the exception to the ops manager as a human task.
- Preempt the lowest-priority slot only when the job is flagged emergency and the scheduling rule says so. Notify the displaced customer through Follow-up.
- Free a slot on cancel. Flag at-risk and no-show from F6's clocks.

## Out of scope

- Prices and deposits.
- The wording of reminders. Follow-up sends those. Scheduling tells it the time.
- Overriding a conflict because the caller is upset.

## Inputs

Qualified contact, skill, area, window, emergency flag, customer choice of slot, technician roster.

## Outputs

Appointment id, job id, status, conflict flag, technician id, or a waitlist terminal.

## Tools

`CalendarPort`, `FieldPort`, `SchedulerPort` for the reminder rows. Notify the displaced customer only by handing Follow-up a send request.

## Handoffs

F6 after confirmation is queued. F9 when a deposit or an approved work order is ready and this charter is matching a technician. F23 after three failed calendar writes. F5 again when F6 or F9 needs a reschedule.

## Done

The customer was only told a time that a successful hold owns, or they were told there is no slot and what happens next. Two concurrent holds for one technician and one range cannot both succeed.

## Must never

Book outside the snapshot's service area to be helpful. Assign an inactive technician. Skip the exclusion constraint in the mock. The mock must be able to fail the same way the database fails.
