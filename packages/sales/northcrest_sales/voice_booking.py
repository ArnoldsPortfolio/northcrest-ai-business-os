"""Real visit slots for the phone receptionist. Times come from this company's technicians and appointments.

The caller never supplies a tenant id. The store's connection is already bound to the dialed number.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from northcrest_sales.voice_intent import PreferredWindow, open_days, parse_preference, skill_for, speak_when

VISIT = timedelta(hours=1)
HORIZON = timedelta(days=8)
LEAD = timedelta(minutes=30)
LIMIT = 3


@dataclass(frozen=True)
class OfferedSlot:
    token: str
    technician_id: str
    starts_at: datetime
    ends_at: datetime
    label: str
    widened: bool

    def public(self) -> dict:
        return {
            "token": self.token,
            "technician_id": self.technician_id,
            "starts_at": self.starts_at.isoformat(),
            "ends_at": self.ends_at.isoformat(),
            "label": self.label,
        }


class VoiceBooking:
    """Search open hours and hold one offered slot. Prices, invoices, and the inbox are not available here."""

    def __init__(self, store, now=None) -> None:
        self._store = store
        self._now = now or (lambda: datetime.now(timezone.utc))

    def search(self, service: str, preference: str, settings: dict, zone: str) -> list[OfferedSlot]:
        techs = self._candidates(service)
        if not techs:
            return []
        name = zone or "America/Los_Angeles"
        today = self._now().astimezone(ZoneInfo(name)).date()
        window = parse_preference(preference, today)
        found = self._collect(techs, settings, name, window, False)
        if found or not window.narrow():
            return found
        return self._collect(techs, settings, name, PreferredWindow(), True)

    def book(self, slot: dict, contact_id: str | None, title: str) -> dict:
        tech = str(slot.get("technician_id") or "")
        if not tech or not self._store.technician_active(tech):
            return {"ok": False, "reason": "technician"}
        try:
            starts = datetime.fromisoformat(str(slot.get("starts_at") or ""))
            ends = datetime.fromisoformat(str(slot.get("ends_at") or ""))
        except ValueError:
            return {"ok": False, "reason": "time"}
        if ends <= starts:
            return {"ok": False, "reason": "time"}
        saved = self._store.insert_visit(contact_id, tech, starts, ends, (title or "Service visit")[:160])
        if not saved:
            return {"ok": False, "reason": "conflict"}
        return {"ok": True, **saved}

    def contact_for_lead(self, lead_id: str | None) -> str | None:
        if not lead_id:
            return None
        return self._store.contact_for_lead(str(lead_id))

    def faq(self, question: str) -> list[str]:
        finder = getattr(self._store, "faq", None)
        if finder is None:
            return []
        return [str(row) for row in finder(question)]

    def _candidates(self, service: str) -> list[dict]:
        techs = list(self._store.active_technicians())
        skill = skill_for(service)
        if not skill:
            return techs
        skilled = [tech for tech in techs if skill in (tech.get("skills") or [])]
        if skilled:
            return skilled
        general = [tech for tech in techs if not (tech.get("skills") or [])]
        return general or techs

    def _collect(self, techs: list[dict], settings: dict, zone: str, window: PreferredWindow, widened: bool) -> list[OfferedSlot]:
        now = self._now()
        busy = self._store.busy_between(now, now + HORIZON)
        found: list[OfferedSlot] = []
        for start in _starts(now, zone, settings, window):
            self._take(found, techs, start, busy, zone, widened)
            if len(found) >= LIMIT:
                return found
        return found

    def _take(self, found: list[OfferedSlot], techs: list[dict], start: datetime, busy: list[dict], zone: str, widened: bool) -> None:
        end = start + VISIT
        for tech in techs:
            if len(found) >= LIMIT or not _free(str(tech["id"]), start, end, busy):
                continue
            token = f"slot-{len(found) + 1}"
            found.append(OfferedSlot(token, str(tech["id"]), start, end, speak_when(start, zone), widened))


class CallerBooking:
    """One lead for this caller, then one visit when a slot is held. A repeat call id does not create a second lead."""

    def __init__(self, intake, booking: VoiceBooking) -> None:
        self._intake = intake
        self._booking = booking

    def capture(self, sid: str, phone: str, name: str, problem: str, urgent: bool) -> dict:
        text = ("URGENT: " if urgent else "") + (problem or "Called, left no details")
        return self._intake.ingest(None, "phone", {"name": name, "phone": phone, "problem": text}, "Phone call", external_id=f"call:{sid}")

    def place(self, sid: str, phone: str, name: str, service: str, slot: dict, urgent: bool) -> dict:
        label = str(slot.get("label") or "")
        problem = f"Visit booked: {service} at {label}".strip()
        lead = self.capture(sid, phone, name, problem, urgent)
        contact = self._booking.contact_for_lead(lead.get("lead_id"))
        try:
            held = self._booking.book(slot, contact, service or "Service visit")
        except Exception:
            held = {"ok": False, "reason": "calendar"}
        return {"lead": lead, "booking": held}


def _starts(now: datetime, zone: str, settings: dict, window: PreferredWindow):
    local_zone = ZoneInfo(zone or "America/Los_Angeles")
    earliest = now.astimezone(local_zone) + LEAD
    open_start = settings.get("open_start") or datetime.min.time()
    open_end = settings.get("open_end") or datetime.max.time()
    days = open_days(settings)
    today = earliest.date()
    for offset in range(8):
        day = today + timedelta(days=offset)
        if day.isoweekday() not in days or (window.day is not None and day != window.day):
            continue
        yield from _day_starts(day, open_start, open_end, local_zone, earliest, window)


def _day_starts(day, open_start, open_end, zone, earliest, window: PreferredWindow):
    cursor = datetime.combine(day, open_start, zone)
    closing = datetime.combine(day, open_end, zone)
    while cursor + VISIT <= closing:
        if cursor >= earliest and _in_window(cursor, window):
            yield cursor
        cursor += timedelta(hours=1)


def _in_window(moment: datetime, window: PreferredWindow) -> bool:
    if window.start is None or window.end is None:
        return True
    local = moment.timetz().replace(tzinfo=None)
    return window.start <= local < window.end


def _free(tech_id: str, start: datetime, end: datetime, busy: list[dict]) -> bool:
    for row in busy:
        if str(row.get("technician_id") or "") != tech_id:
            continue
        if row["starts_at"] < end and row["ends_at"] > start:
            return False
    return True
