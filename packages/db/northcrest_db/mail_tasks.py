"""Find requests and deadlines in an email. Plain rules, so each suggestion can show the sentence it came from."""

import re
from datetime import datetime, timedelta, timezone

_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
_ASK = re.compile(
    r"(\b(can|could|would|will) you\b|\bplease\b|\bi need\b|\bwe need\b|\bneed (you|a|the|it|to)\b|\bsend (me|us)\b|\bconfirm\b|\blet (me|us) know\b)",
    re.I,
)
_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_DAY = re.compile(r"\b(?:by|before|on|until|next)\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", re.I)
_IN_DAYS = re.compile(r"\bin (\d{1,2}) days?\b", re.I)


def due_date(sentence: str, now: datetime) -> datetime | None:
    """A deadline in the sentence, at 5 pm UTC that day. None when there is no clear date."""
    today = now.astimezone(timezone.utc).replace(hour=17, minute=0, second=0, microsecond=0)
    text = sentence.lower()
    if re.search(r"\b(today|tonight|asap|end of day|eod)\b", text):
        return today
    if re.search(r"\btomorrow\b", text):
        return today + timedelta(days=1)
    found = _IN_DAYS.search(text)
    if found:
        return today + timedelta(days=int(found.group(1)))
    named = _DAY.search(text)
    if named:
        ahead = (_WEEKDAYS.index(named.group(1).lower()) - now.weekday()) % 7 or 7
        return today + timedelta(days=ahead)
    return None


def extract_tasks(body: str, now: datetime | None = None) -> list[dict]:
    """Up to three suggested tasks: one per sentence that asks for something, with a due date when the sentence names one."""
    stamp = now or datetime.now(timezone.utc)
    found = []
    for raw in _SENTENCE.split(body):
        sentence = " ".join(raw.split())
        if len(sentence) < 8 or not _ASK.search(sentence):
            continue
        title = sentence.rstrip("?.! ")
        found.append({"title": title[:200], "due_at": due_date(sentence, stamp), "source_text": sentence[:600]})
    return found[:3]
