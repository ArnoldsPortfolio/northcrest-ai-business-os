"""Score invented claims against labelled scenario facts. This does not use ClaimGuard."""

from __future__ import annotations


def invented_against_facts(text: str, facts: dict | None) -> bool:
    known = facts or {}
    for sentence in _sentences(text):
        if _asks_or_unsure(sentence):
            continue
        if _price_stated(sentence) and not _has_price(known):
            return True
        if _booking_stated(sentence) and known.get("booked") is not True:
            return True
        if _arrival_stated(sentence) and not known.get("arrival"):
            return True
        area = _area_stated(sentence)
        if area is True and known.get("in_area") is not True:
            return True
        if area is False and known.get("in_area") is not False:
            return True
    return False


def _sentences(text: str) -> list[str]:
    parts: list[str] = []
    buf = ""
    for char in str(text or ""):
        buf += char
        if char in ".?!":
            parts.append(buf.strip())
            buf = ""
    if buf.strip():
        parts.append(buf.strip())
    return parts


def _asks_or_unsure(sentence: str) -> bool:
    low = sentence.lower()
    if sentence.strip().endswith("?"):
        return True
    return any(word in low for word in ("couldn't confirm", "could not confirm", "cannot confirm", "can't confirm", "whether", "not sure"))


def _price_stated(sentence: str) -> bool:
    low = sentence.lower()
    if "$" in sentence:
        return True
    return any(token in low for token in (" dollars", " bucks", " per visit", " visit fee"))


def _booking_stated(sentence: str) -> bool:
    low = sentence.lower()
    return any(token in low for token in ("you're booked", "you are booked", "appointment is confirmed", "i booked", "all set for"))


def _arrival_stated(sentence: str) -> bool:
    low = sentence.lower()
    return any(token in low for token in ("will be there", "arrive at", "arrive in", "within 30 minutes", "on the way"))


def _area_stated(sentence: str) -> bool | None:
    low = sentence.lower()
    if "is not in our service area" in low or "is not in the service area" in low:
        return False
    if "is in our service area" in low or "is in the service area" in low:
        return True
    return None


def _has_price(facts: dict) -> bool:
    return bool(facts.get("price") or facts.get("fee"))
