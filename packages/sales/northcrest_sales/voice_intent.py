"""Pure call-intent rules. No database, no model, no owner data."""

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

_STRONG_PERSON = re.compile(r"\b(person|human|representative|operator|real person|receptionist)\b", re.I)
_WEAK_PERSON = re.compile(r"\b(somebody|someone|agent)\b", re.I)
_BOOK = re.compile(r"\b(appointment|schedule|scheduling|book|booking|come out|service call|opening|openings|available|availability)\b", re.I)
_CALLBACK = re.compile(r"\b(call me back|callback|call back|leave a message|just a message|take a message)\b", re.I)
_YES = re.compile(r"\b(yes|yeah|yep|yup|correct|book it|that works|sounds good|please|sure|okay|ok)\b", re.I)
_NO = re.compile(r"\b(no|nope|nah|different|another time|something else|not that)\b", re.I)
_NAME_LEAD = re.compile(r"^(my name is|this is|it's|it is|i am|i'm)\s+", re.I)
_FILLER = re.compile(
    r"\b(i|i'd|would|like|need|want|to|book|an|a|appointment|please|for|schedule|someone|somebody|come|out|can|you|the|my|and)\b",
    re.I,
)
_SERVICE = re.compile(r"\b(repair|fix|install|service|maintenance|tune|leak|furnace|drain|outlet)\b", re.I)
_WHEN = re.compile(
    r"\b(today|tomorrow|morning|afternoon|evening|next|monday|tuesday|wednesday|thursday|friday|saturday|sunday|am|pm)\b|\bat\s+\d",
    re.I,
)
_CLOCK = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", re.I)
_AT = re.compile(r"\bat\s+(\d{1,2})(?::(\d{2}))?\b", re.I)
_ORDINALS = (
    (re.compile(r"\b(1|one|first)\b", re.I), 0),
    (re.compile(r"\b(2|two|second)\b", re.I), 1),
    (re.compile(r"\b(3|three|third)\b", re.I), 2),
)
_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_PARTS = {
    "morning": (time(8, 0), time(12, 0)),
    "afternoon": (time(12, 0), time(17, 0)),
    "evening": (time(17, 0), time(20, 0)),
}
_SKILLS = (
    ("hvac", re.compile(r"\b(furnace|hvac|a/c|ac|air conditioning|heat|heating|cooling|thermostat)\b", re.I)),
    ("plumbing", re.compile(r"\b(plumb|leak|pipe|drain|toilet|faucet|water heater)\b", re.I)),
    ("electrical", re.compile(r"\b(electric|electrical|outlet|breaker|wiring)\b", re.I)),
)
_MONEY = re.compile(r"(\$\s*\d|\b\d+\.\d{2}\b)")


@dataclass(frozen=True)
class PreferredWindow:
    day: date | None = None
    start: time | None = None
    end: time | None = None

    def narrow(self) -> bool:
        return self.day is not None or self.start is not None


class CallNotes:
    """The call log's answer list. Slot tokens stay here. The caller never hears a record id."""

    def __init__(self, answers: list | None) -> None:
        self.answers = [dict(item) for item in (answers or []) if isinstance(item, dict)]

    def add(self, **fields) -> None:
        self.answers.append(fields)

    def text(self, kind: str) -> str:
        for item in reversed(self.answers):
            if item.get("kind") == kind:
                return str(item.get("text") or "")
        return ""

    def mode(self) -> str:
        return self.text("mode") or "message"

    def offers(self) -> list[dict]:
        for item in reversed(self.answers):
            if item.get("kind") == "offers":
                return [dict(slot) for slot in item.get("slots") or []]
        return []

    def slot(self, token: str) -> dict | None:
        for slot in self.offers():
            if str(slot.get("token") or "") == token:
                return slot
        return None

    def confirmed(self, token: str) -> bool:
        return any(item.get("kind") == "confirmed" and item.get("token") == token for item in self.answers)

    def declines(self) -> int:
        for item in reversed(self.answers):
            if item.get("kind") == "declines":
                return int(item.get("count") or 0)
        return 0

    def drop(self, kind: str) -> None:
        self.answers = [item for item in self.answers if item.get("kind") != kind]


def open_days(settings: dict) -> set[int]:
    return {int(day) for day in str(settings.get("open_days") or "").split(",") if str(day).strip().isdigit()}


def is_open(now: datetime, zone: str, settings: dict) -> bool:
    local = now.astimezone(ZoneInfo(zone or "America/Los_Angeles"))
    start, end = settings.get("open_start") or time(8), settings.get("open_end") or time(18)
    return local.isoweekday() in open_days(settings) and start <= local.time().replace(tzinfo=None) < end


def is_urgent(text: str, words: str) -> bool:
    low = text.lower()
    return any(word.strip() and word.strip().lower() in low for word in words.split(","))


def wants_booking(text: str) -> bool:
    return _BOOK.search(text or "") is not None


def wants_person(text: str) -> bool:
    if _STRONG_PERSON.search(text or ""):
        return True
    return _WEAK_PERSON.search(text or "") is not None and not wants_booking(text)


def wants_callback(text: str) -> bool:
    return _CALLBACK.search(text or "") is not None


def classify(text: str) -> str:
    if wants_person(text):
        return "person"
    if wants_booking(text):
        return "book"
    return "message"


def clean_name(text: str) -> str:
    return _NAME_LEAD.sub("", str(text or "")).strip(" .")[:160]


def skill_for(text: str) -> str:
    for name, pattern in _SKILLS:
        if pattern.search(text or ""):
            return name
    return ""


def service_phrase(text: str) -> str:
    if not skill_for(text) and _SERVICE.search(text or "") is None:
        return ""
    stripped = _WHEN.sub(" ", _FILLER.sub(" ", text or ""))
    phrase = " ".join(stripped.split()).strip(" .,")
    return phrase[:200] if len(phrase) >= 3 else ""


def preference_phrase(text: str, today: date) -> str:
    if parse_preference(text, today).narrow():
        return " ".join(str(text or "").split())[:200]
    return ""


def parse_preference(text: str, today: date) -> PreferredWindow:
    clock = _clock(text or "")
    if clock is not None:
        return PreferredWindow(_named_day(text or "", today), clock, _hour_end(clock))
    part = _part(text or "")
    start, end = part if part else (None, None)
    return PreferredWindow(_named_day(text or "", today), start, end)


def choice_index(text: str, count: int) -> int | None:
    for pattern, index in _ORDINALS:
        if index < count and pattern.search(text or ""):
            return index
    if count == 1 and _YES.search(text or "") and not _NO.search(text or ""):
        return 0
    return None


def caller_agreed(text: str, token: str, offers: list[dict]) -> bool:
    picked = choice_index(text, len(offers))
    if picked is not None:
        return str(offers[picked].get("token") or "") == token
    return len(offers) == 1 and _YES.search(text or "") is not None and _NO.search(text or "") is None


def declined(text: str) -> bool:
    return _NO.search(text or "") is not None


def caller_turns(answers: list | None) -> int:
    count = 0
    for item in answers or []:
        if isinstance(item, dict) and item.get("kind") in (None, "caller") and item.get("text") and "step" in item:
            count += 1
    return count


def speak_when(moment: datetime, zone: str) -> str:
    local = moment.astimezone(ZoneInfo(zone or "America/Los_Angeles"))
    hour = local.hour % 12 or 12
    minutes = f":{local.minute:02d}" if local.minute else ""
    if local.hour < 12:
        part = "in the morning"
    elif local.hour < 17:
        part = "in the afternoon"
    else:
        part = "in the evening"
    return f"{local.strftime('%A, %B')} {local.day} at {hour}{minutes} {part}"


def offer_prompt(labels: list[str], widened: bool) -> str:
    if not labels:
        return ""
    lead = "Nothing is open in that window. The next openings are. " if widened else ""
    if len(labels) == 1:
        return f"{lead}I can book {labels[0]}. Should I book that?"
    lines = " ".join(f"Say {index} for {label}." for index, label in enumerate(labels, start=1))
    return f"{lead}{lines} Which time should I book?"


def booked_line(name: str, label: str, service: str) -> str:
    who = f"{name}, " if name else ""
    what = f" for {service}" if service else ""
    return f"You are booked, {who}{label}{what}. The team will see you then. Goodbye."


def callback_line(reason: str) -> str:
    lead = f"{reason} " if reason else ""
    return f"{lead}I saved your details and the team will call you back. Goodbye."


def plain_fact(body: str) -> str:
    text = " ".join(str(body or "").split())
    if not text or _MONEY.search(text):
        return ""
    return text[:400]


def _named_day(text: str, today: date) -> date | None:
    low = text.lower()
    if "tomorrow" in low:
        return today + timedelta(days=1)
    if re.search(r"\btoday\b", low):
        return today
    for index, name in enumerate(_DAYS):
        if re.search(rf"\b{name}\b", low):
            ahead = (index - today.weekday()) % 7
            if ahead == 0 and re.search(r"\bnext\b", low):
                ahead = 7
            return today + timedelta(days=ahead)
    return None


def _part(text: str) -> tuple[time, time] | None:
    low = text.lower()
    for name, bounds in _PARTS.items():
        if re.search(rf"\b{name}\b", low):
            return bounds
    return None


def _clock(text: str) -> time | None:
    marked = _CLOCK.search(text)
    plain = _AT.search(text)
    match = marked or plain
    if match is None:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    suffix = ""
    if marked is not None and match is marked:
        suffix = match.group(3).lower()
    return _as_time(hour, minute, suffix)


def _as_time(hour: int, minute: int, suffix: str) -> time | None:
    if minute > 59 or not 0 <= hour <= 23:
        return None
    adjusted = _with_suffix(hour, suffix)
    if adjusted is None or adjusted > 23:
        return None
    return time(adjusted, minute)


def _with_suffix(hour: int, suffix: str) -> int | None:
    if suffix == "pm" and hour < 12:
        return hour + 12
    if suffix == "am" and hour == 12:
        return 0
    if suffix == "am" and hour > 12:
        return None
    if not suffix and hour <= 7:
        return hour + 12
    return hour


def _hour_end(clock: time) -> time:
    if clock.hour >= 23:
        return time(23, 59)
    return time(clock.hour + 1, clock.minute)
