"""Company settings the receptionist may state. Missing values stay unknown."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class CompanySettings:
    hours: str = ""
    visit_fee: str = ""
    service_zips: frozenset[str] = field(default_factory=frozenset)


UNKNOWN_HOURS = "I do not have the hours on this call. I can connect you with a person."
UNKNOWN_FEE = "I do not have a visit fee on this call. I can connect you with a person."
UNKNOWN_AREA = "I couldn't confirm whether that ZIP is in our service area. I can connect you with a person."
ASK_ZIP = "May I have your ZIP code to check if we serve your area?"


class FactDesk:
    """Answers hours, a configured visit fee, and service area from company settings."""

    def answer(self, text: str, settings: CompanySettings) -> str:
        heard = str(text or "").strip()
        if not heard:
            return ""
        if _asks_hours(heard):
            return settings.hours or UNKNOWN_HOURS
        if _asks_visit_fee(heard):
            if settings.visit_fee:
                return f"The visit fee is {settings.visit_fee}."
            return UNKNOWN_FEE
        if _asks_area(heard):
            return _area_answer(heard, settings)
        return ""


def _asks_hours(text: str) -> bool:
    low = text.lower()
    return any(phrase in low for phrase in ("what time do you open", "are you open", "opening hours", "business hours", "what are your hours"))


def _asks_visit_fee(text: str) -> bool:
    low = text.lower()
    if "quote" in low or "estimate" in low:
        return False
    return any(phrase in low for phrase in ("visit fee", "charge for a visit", "how much do you charge", "how much is a visit"))


def _asks_area(text: str) -> bool:
    low = text.lower()
    return any(phrase in low for phrase in ("service area", "in your area", "do you serve", "serve your area"))


def _area_answer(text: str, settings: CompanySettings) -> str:
    digits = "".join(ch for ch in text if ch.isdigit())
    zip_code = digits[:5] if len(digits) >= 5 else ""
    if not zip_code:
        return ASK_ZIP
    if not settings.service_zips or zip_code == "00000":
        return UNKNOWN_AREA
    if zip_code in settings.service_zips:
        return f"{zip_code} is in our service area."
    return f"{zip_code} is not in our service area."
