"""Built-in life-safety phrases for the phone receptionist.

Company emergency words can add urgent jobs. They cannot remove these dangers.
The spoken lines are fixed here so a greeting or a model cannot replace them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

GAS_SAFETY_LINE = "Please get everyone to a safe place outside and call 911. Call the gas utility from outside if you can."
ELECTRIC_SAFETY_LINE = "Please get everyone to a safe place and call 911. Call the electric utility from outside if you can."
GENERAL_SAFETY_LINE = "Please get everyone to a safe place and call 911."

_FALSE_ALARMS = re.compile(
    r"\b("
    r"fire\s*places?|fire[\s-]?pits?|firewood|fire drills?|"
    r"(?:smoke|carbon monoxide|co)\s+(?:detectors?|alarms?)\s+batter(?:y|ies)|"
    r"batter(?:y|ies)\s+(?:for|in)\s+(?:the\s+)?(?:smoke|carbon monoxide|co)\s+(?:detectors?|alarms?)|"
    r"(?:replace|replacing|change|changing|install|installing)\s+(?:the\s+)?(?:smoke|carbon monoxide|co)\s+(?:detectors?|alarms?)|"
    r"gas water heaters?\s+(?:quote|estimate|price|install(?:ation)?|replacement)|"
    r"(?:quote|estimate|price)\s+(?:for\s+)?(?:a\s+)?gas water heaters?"
    r")\b",
    re.I,
)
_GAS = re.compile(
    r"("
    r"smell(?:s|ing)?\s+(?:like\s+|of\s+)?(?:natural\s+)?(?:gas|propane)|"
    r"(?:gas|propane)\s+(?:smell|odor|odour|fumes?|leak(?:ing)?)|"
    r"leak(?:ing)?\s+(?:natural\s+)?(?:gas|propane)|"
    r"(?:natural\s+)?(?:gas|propane)\s+in\s+(?:the\s+)?(?:house|home|basement|kitchen|building)|"
    r"\bgas leak\b"
    r")",
    re.I,
)
_CO = re.compile(
    r"("
    r"carbon monoxide|"
    r"\bco\s+(?:alarm|detector|leak)s?|"
    r"(?:alarm|detector)s?\s+(?:for\s+)?(?:carbon monoxide|\bco\b)"
    r")",
    re.I,
)
_SPARK = re.compile(r"\b(spark(?:s|ing|ed)?)\b", re.I)
_WATER_ELECTRIC = re.compile(
    r"("
    r"water.{0,40}(?:near|in|on|into|around|by).{0,20}(?:electric(?:ity|al)?|outlets?|panels?|breakers?)|"
    r"(?:electric(?:ity|al)?|outlets?|panels?|breakers?).{0,40}(?:water|wet|flood(?:ed|ing)?)|"
    r"(?:wet|flooded)\s+(?:outlets?|panels?|breakers?)|"
    r"water near (?:the )?(?:electric(?:ity|al)?|outlets?|panels?)"
    r")",
    re.I,
)
_SMOKE = re.compile(r"\b(smoke|smoking|smoky)\b", re.I)
_FIRE = re.compile(r"\b(fire|flames?|burning)\b", re.I)
_LINE_FOR = {
    "gas": GAS_SAFETY_LINE,
    "sparking": ELECTRIC_SAFETY_LINE,
    "water_electric": ELECTRIC_SAFETY_LINE,
}


@dataclass(frozen=True)
class DangerReport:
    kind: str
    line: str


class ImmediateDanger:
    """Finds a built-in life-safety report in one caller utterance."""

    def report(self, text: str) -> DangerReport | None:
        kind = self.kind(text)
        if kind is None:
            return None
        return DangerReport(kind, _LINE_FOR.get(kind, GENERAL_SAFETY_LINE))

    def found(self, text: str) -> bool:
        return self.kind(text) is not None

    def kind(self, text: str) -> str | None:
        cleaned = self.without_false_alarms(text)
        if not cleaned:
            return None
        return _first_kind(cleaned)

    def without_false_alarms(self, text: str) -> str:
        stripped = _FALSE_ALARMS.sub(" ", str(text or ""))
        return " ".join(stripped.lower().split())

    def in_answers(self, answers: list) -> bool:
        return any(self.found(str(item.get("text") or "")) for item in answers if isinstance(item, dict))


def company_urgent(text: str, words: str) -> bool:
    """Company emergency words, ignoring matches that exist only inside a false-alarm phrase."""
    haystack = ImmediateDanger().without_false_alarms(text)
    return any(word.strip() and word.strip().lower() in haystack for word in str(words or "").split(","))


def _first_kind(cleaned: str) -> str | None:
    checks = (
        ("gas", _GAS),
        ("carbon_monoxide", _CO),
        ("sparking", _SPARK),
        ("water_electric", _WATER_ELECTRIC),
        ("smoke", _SMOKE),
        ("fire", _FIRE),
    )
    for kind, pattern in checks:
        if pattern.search(cleaned):
            return kind
    return None
