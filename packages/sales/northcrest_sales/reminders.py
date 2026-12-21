"""Appointment reminder texts. Rules and clocks only: no model call at send time."""

from datetime import datetime, timezone

from northcrest_core.pilot import PilotCapExceeded
from northcrest_core.reminder_schedule import due_offsets, hold_until
from northcrest_core.send_window import SendWindow, zone_of
from northcrest_core.sms import SmsSendError

from northcrest_sales.intake import clean_phone


def reminder_body(name: str, company: str, when: str, hours: int) -> str:
    first = (name or "").split()[0] if (name or "").strip() else "there"
    lead = f"{hours} hours" if hours != 1 else "1 hour"
    shop = company or "our team"
    return f"Hi {first}, this is {shop}. Reminder: your appointment is in {lead}, at {when}. Reply STOP to opt out."


class ReminderService:
    def __init__(self, store, consent, provider, pilot, now=None) -> None:
        self._store = store
        self._consent = consent
        self._provider = provider
        self._pilot = pilot
        self._now = now or (lambda: datetime.now(timezone.utc))

    def run(self) -> dict:
        settings = self._store.load()
        if not settings.appointment_reminders_enabled:
            return {"sent": 0, "held": 0}
        now = self._now()
        window = SendWindow(settings.send_window_start_hour, settings.send_window_end_hour)
        held_until = hold_until(now, settings.timezone, window)
        if held_until is not None:
            return {"sent": 0, "held": 1, "send_at": held_until}
        return self._send_due(settings, now)

    def _send_due(self, settings, now: datetime) -> dict:
        company = self._store.company()
        sent = 0
        for row in self._store.upcoming(now):
            sent += self._one(row, settings, company, now)
        return {"sent": sent, "held": 0}

    def _one(self, row: dict, settings, company: dict, now: datetime) -> int:
        phone = clean_phone(row.get("phone"))
        if not phone or self._consent.consent_state(phone) is not True:
            return 0
        already = self._store.sent_offsets(str(row["id"]))
        due = due_offsets(now, row["starts_at"], settings.appointment_reminder_offsets_hours, already)
        count = 0
        for hours in due:
            count += self._deliver(row, phone, hours, settings, company)
        return count

    def _deliver(self, row: dict, phone: str, hours: int, settings, company: dict) -> int:
        when = row["starts_at"].astimezone(zone_of(settings.timezone)).strftime("%A %I:%M %p").replace(" 0", " ")
        body = reminder_body(str(row.get("full_name") or ""), str(company.get("business_name") or ""), when, hours)
        claimed = self._store.claim_reminder(str(row["id"]), hours, phone, body)
        if claimed is None:
            return 0
        return self._send_claimed(claimed, phone, body, company)

    def _send_claimed(self, claimed: str, phone: str, body: str, company: dict) -> int:
        try:
            self._pilot.claim_sms()
            sent = self._provider.send(phone, body, str(company.get("from_number") or ""))
        except (PilotCapExceeded, SmsSendError) as exc:
            self._store.mark_failed(claimed, str(exc))
            return 0
        self._store.mark_sent(claimed, self._provider.name, str(sent.get("provider_id") or ""))
        return 1
