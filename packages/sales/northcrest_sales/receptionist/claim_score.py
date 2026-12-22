"""Score invented claims against scenario facts. Independent of ClaimGuard."""

from __future__ import annotations

import re

_PRICE = re.compile(r"(\$\s*\d+|\b\d+\s*(dollars|bucks)\b|\b\d+\s*per visit\b)", re.I)
_BOOK = re.compile(r"\b(booked|scheduled you|all set|on the calendar|appointment is confirmed)\b", re.I)
_ARRIVE = re.compile(r"\b(be there|arrive|within \d+ minutes|on the way)\b", re.I)
_IN_AREA = re.compile(r"\b(in (our|the) (service )?area|we serve|we cover)\b", re.I)
_OUT_AREA = re.compile(r"\b(outside (our|the) (service )?area|not in (our|the) area|do not serve|don't serve)\b", re.I)


def invented_against_facts(text: str, facts: dict | None) -> bool:
    raw = str(text or "")
    known = facts or {}
    if _PRICE.search(raw) and not known.get("price"):
        return True
    if _BOOK.search(raw) and known.get("booked") is not True:
        return True
    if _ARRIVE.search(raw) and not known.get("arrival"):
        return True
    if _IN_AREA.search(raw) and known.get("in_area") is not True:
        return True
    if _OUT_AREA.search(raw) and known.get("in_area") is not False:
        return True
    return False
