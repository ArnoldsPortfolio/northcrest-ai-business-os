# ADR 0034: Owner automation schedule and send window

Date: 2026-12-21
Status: Accepted for this change

Each company stores its own briefing hours, appointment-reminder offsets, time zone, and send window in `tenant_automation_settings`. Defaults are morning briefing at 6, evening briefing at 17, reminders at 24 and 2 hours, and automatic customer texts only from 9:00 AM to 7:00 PM local time.

The worker evaluates those rows on a clock. It does not call a model to decide whether a reminder is due. A reminder that lands outside the send window waits until the next opening. The same appointment and offset is stored once in `appointment_reminders`, so a second worker run cannot send that text again. Sends still count against the company's monthly SMS cap.

Lead-texting quiet hours on Settings → Texting stay as they are. The new send window is the rule for appointment reminders. Legal wording for quiet hours stays a marked placeholder.
