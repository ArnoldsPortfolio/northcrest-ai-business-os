"""Caller slots. Any order, never re-ask a filled field, one-field correction."""

from __future__ import annotations

from dataclasses import dataclass, field

SLOT_NAMES = (
    "problem_summary",
    "trade",
    "urgency",
    "zip_or_area",
    "caller_name",
    "callback_phone",
    "street_address",
    "selected_slot_id",
    "appointment_time",
    "caller_confirmed",
    "intent",
)

_DIGITS = {
    "0": "zero",
    "1": "one",
    "2": "two",
    "3": "three",
    "4": "four",
    "5": "five",
    "6": "six",
    "7": "seven",
    "8": "eight",
    "9": "nine",
}

_ONES = (
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
)
_TENS = ("", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")

_STREET = {
    "st": "Street",
    "st.": "Street",
    "ave": "Avenue",
    "ave.": "Avenue",
    "rd": "Road",
    "rd.": "Road",
    "blvd": "Boulevard",
    "blvd.": "Boulevard",
    "dr": "Drive",
    "dr.": "Drive",
    "ln": "Lane",
    "ln.": "Lane",
    "ct": "Court",
    "ct.": "Court",
}


@dataclass
class CallerSlots:
    values: dict[str, str] = field(default_factory=dict)
    asked: set[str] = field(default_factory=set)
    corrected: str | None = None

    def filled(self, name: str) -> bool:
        return bool(str(self.values.get(name) or "").strip())

    def get(self, name: str) -> str:
        return str(self.values.get(name) or "").strip()

    def apply(self, updates: dict[str, str]) -> None:
        """Accept any slot at any time. A filled slot stays unless correct() is used."""
        for name, raw in updates.items():
            self._accept(name, raw)

    def correct(self, name: str, value: str) -> None:
        """Change one field. Other slots stay as they were."""
        if name not in SLOT_NAMES:
            raise ValueError(f"unknown slot {name}")
        text = str(value or "").strip()
        if not text:
            raise ValueError(f"{name} cannot be cleared by a correction")
        self.values[name] = text
        self.corrected = name

    def missing(self, required: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(name for name in required if not self.filled(name))

    def next_to_ask(self, required: tuple[str, ...]) -> str | None:
        missing = self.missing(required)
        return missing[0] if missing else None

    def mark_asked(self, name: str) -> None:
        self.asked.add(name)

    def should_ask(self, name: str) -> bool:
        return not self.filled(name)

    def _accept(self, name: str, raw: str) -> None:
        if name not in SLOT_NAMES:
            return
        text = str(raw or "").strip()
        if not text or self.filled(name):
            return
        self.values[name] = text


class SpeechFormatter:
    """Turn numbers, times, and addresses into speakable words."""

    def phone(self, value: str) -> str:
        digits = "".join(ch for ch in value if ch.isdigit())
        if len(digits) == 11 and digits.startswith("1"):
            digits = digits[1:]
        if len(digits) != 10:
            return self.digits(digits or value)
        parts = (digits[:3], digits[3:6], digits[6:])
        return ", ".join(self.digits(part) for part in parts)

    def digits(self, value: str) -> str:
        spoken = [_DIGITS[ch] for ch in value if ch in _DIGITS]
        return " ".join(spoken) if spoken else value

    def zip_code(self, value: str) -> str:
        digits = "".join(ch for ch in value if ch.isdigit())
        return self.digits(digits) if digits else value

    def clock(self, hour: int, minute: int = 0) -> str:
        suffix = "A M" if hour < 12 else "P M"
        display = hour % 12 or 12
        if minute == 0:
            return f"{self.cardinal(display)} {suffix}"
        return f"{self.cardinal(display)} {self.cardinal(minute)} {suffix}"

    def address(self, value: str) -> str:
        words = []
        for token in value.replace(",", " ").split():
            words.append(self._address_token(token))
        return " ".join(words)

    def cardinal(self, number: int) -> str:
        if number < 0 or number > 99:
            return self.digits(str(number))
        if number < 20:
            return _ONES[number]
        tens, ones = divmod(number, 10)
        if ones == 0:
            return _TENS[tens]
        return f"{_TENS[tens]} {_ONES[ones]}"

    def _address_token(self, token: str) -> str:
        lower = token.lower()
        if lower in _STREET:
            return _STREET[lower]
        if token.isdigit():
            return self._house_number(token)
        return token

    def _house_number(self, token: str) -> str:
        if len(token) <= 2:
            return self.cardinal(int(token))
        return self.digits(token)
