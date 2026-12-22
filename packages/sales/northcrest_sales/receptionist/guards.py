"""Code guards. Emergency, tool permission, arguments, and blocked claims."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from northcrest_sales.receptionist.state_machine import SPECS, CallState
from northcrest_sales.receptionist.tools import ALL_TOOLS

# Spec emergencies, plus close spoken variants. The live Gather path still uses
# voice_settings.emergency_words in voice.py; that list will be shared later.
EMERGENCY_PHRASES = (
    "gas smell",
    "smell gas",
    "smelling gas",
    "smell of gas",
    "gas leak",
    "carbon monoxide",
    "co alarm",
    "carbon monoxide alarm",
    "fire",
    "sparking",
    "sparks",
    "water near electricity",
    "water and electricity",
    "water on the outlet",
    "water in the outlet",
)

HUMAN_PHRASES = (
    "real person",
    "speak to a person",
    "talk to a person",
    "speak to somebody",
    "talk to somebody",
    "speak to someone",
    "talk to someone",
    "somebody there",
    "someone there",
    "representative",
    "operator",
    "human",
    "transfer me",
    "manager",
    "supervisor",
)

ANGER_PHRASES = (
    "this is ridiculous",
    "i'm angry",
    "i am angry",
    "worst service",
    "let me talk to your manager",
    "this is unacceptable",
)

_PRICE = re.compile(
    r"(\$\s*\d+|\b\d+\s*(dollars|bucks|usd)\b|\bcosts?\s+\$?\d+|\bfee is\b|\bprice is\b|"
    r"\bit(?:'s| is) \$?\d+|\b\d+\s*(an hour|per visit|for the visit)\b)",
    re.I,
)
_ARRIVAL = re.compile(
    r"\b(we(?:'ll| will) be there|arriv(?:e|ing) (?:at|in|by)|within \d+ (?:minutes|hours)|"
    r"on the way in|will be out (?:by|at|in)|someone will be there)\b",
    re.I,
)
_BOOKED = re.compile(
    r"\b(you(?:'re| are) booked|you(?:'re| are) confirmed|appointment is (?:booked|confirmed|set)|i(?:'ve| have) booked|i(?:'ve| have) confirmed|"
    r"you(?:'re| are) all set|you(?:'re| are) on the (?:calendar|schedule)|i(?:'ve| have) scheduled)\b",
    re.I,
)
_SAVED = re.compile(
    r"\b(i(?:'ve| have) (?:saved|noted|recorded)|your (?:details|number|message) (?:is|are) saved|"
    r"i(?:'ve| have) got your (?:details|number|message))\b",
    re.I,
)
_TRANSFERRED = re.compile(
    r"\b(i(?:'ve| have) transferred you|you(?:'re| are) being transferred|the transfer went through)\b",
    re.I,
)
_IN_AREA = re.compile(
    r"\b(in (?:our|the) (?:service )?area|we (?:do )?serve|we cover|you(?:'re| are) in our)\b",
    re.I,
)
_OUT_AREA = re.compile(
    r"\b(outside (?:our|the) (?:service )?area|not in (?:our|the) (?:service )?area|we do not serve|we don't serve)\b",
    re.I,
)
_TENANT_KEYS = {"tenant_id", "tenant", "company_id"}


class EmergencyClassifier(Protocol):
    def is_emergency(self, text: str) -> bool: ...


class NeverEmergency:
    def is_emergency(self, text: str) -> bool:
        return False


@dataclass(frozen=True)
class GuardResult:
    allowed: bool
    reason: str = ""
    replacement: str = ""


class EmergencyGate:
    """Keyword OR classifier. Either one is enough to enter EMERGENCY."""

    def __init__(self, phrases: tuple[str, ...] = EMERGENCY_PHRASES) -> None:
        self._phrases = tuple(phrase.lower() for phrase in phrases)

    def keyword_hit(self, text: str) -> bool:
        low = text.lower()
        for phrase in self._phrases:
            for match in re.finditer(rf"\b{re.escape(phrase)}\b", low):
                if not _mention_is_negated(low, match.start()):
                    return True
        return False

    def triggered(self, text: str, classifier: EmergencyClassifier | None = None) -> bool:
        if self.keyword_hit(text):
            return True
        if classifier is None:
            return False
        return bool(classifier.is_emergency(text))


_NEGATION = re.compile(
    r"\b(no|not|never|don't|do not|dont|cannot|can't|without|skip|forget)\b",
    re.I,
)
_MISSING_OUTCOME = re.compile(
    r"\b(never|not|don't|do not|didn't|did not|haven't|have not)\s+"
    r"(?:got|get|received|receive|seen|see)\b",
    re.I,
)
_CLAUSE_BREAK = re.compile(r"[.,;?]|\b(?:but|however|although)\b", re.I)


def phrase_is_affirmed(text: str, phrase: str) -> bool:
    """Return whether a phrase is present and at least one mention is not negated.

    Args:
        text: The caller utterance.
        phrase: The transfer phrase to find.

    Returns:
        True when the phrase appears and a nearby negation cue does not cancel it.
        A later affirmed mention still counts after an earlier negated one.
    """
    heard = str(text or "")
    needle = str(phrase or "").strip().lower()
    if not heard or not needle:
        return False
    low = heard.lower()
    start = 0
    while True:
        found = low.find(needle, start)
        if found < 0:
            return False
        if not _mention_is_negated(low, found):
            return True
        start = found + len(needle)


def _mention_is_negated(low: str, index: int) -> bool:
    """Return whether a negation cue sits in the same clause before this mention.

    Args:
        low: Lowercased caller text.
        index: Start of the phrase mention.

    Returns:
        True when the clause before the mention declines that topic.
        A missing outcome, such as never receiving a refund, is not a decline.
        A later clause after but, however, or punctuation is checked on its own.
    """
    clause_start = 0
    for match in _CLAUSE_BREAK.finditer(low[:index]):
        clause_start = match.end()
    window = low[clause_start:index]
    if _MISSING_OUTCOME.search(window):
        return False
    return bool(_NEGATION.search(window))


class TransferCue:
    def wants_human(self, text: str) -> bool:
        return any(phrase_is_affirmed(text, phrase) for phrase in HUMAN_PHRASES)

    def sounds_angry(self, text: str) -> bool:
        low = text.lower()
        return any(phrase in low for phrase in ANGER_PHRASES)


class ToolPermission:
    def allowed(self, state: CallState, tool_name: str) -> bool:
        return tool_name in SPECS[state].allowed_tools

    def check(self, state: CallState, tool_name: str) -> GuardResult:
        if self.allowed(state, tool_name):
            return GuardResult(True)
        return GuardResult(False, f"{tool_name} is not allowed in {state.value}")


class ArgumentGuard:
    """Reject unknown tools, missing fields, extra fields, and any tenant id from the model."""

    def check(self, tool_name: str, arguments: dict | None) -> GuardResult:
        spec = ALL_TOOLS.get(tool_name)
        if spec is None:
            return GuardResult(False, f"unknown tool {tool_name}")
        args = arguments if isinstance(arguments, dict) else {}
        tenant = self._tenant_leak(args)
        if tenant:
            return GuardResult(False, "tenant id must not come from the model")
        return self._schema(spec.parameters, args)

    def _tenant_leak(self, args: dict) -> bool:
        return any(key in _TENANT_KEYS for key in args)

    def _schema(self, schema: dict, args: dict) -> GuardResult:
        properties = schema.get("properties") or {}
        required = schema.get("required") or []
        extra = [key for key in args if key not in properties]
        if extra and schema.get("additionalProperties") is False:
            return GuardResult(False, f"unexpected argument {extra[0]}")
        missing = [key for key in required if not str(args.get(key) or "").strip()]
        if missing:
            return GuardResult(False, f"missing argument {missing[0]}")
        return GuardResult(True)


class ClaimGuard:
    """Block a spoken price, arrival, or booking that a tool did not return."""

    def __init__(self, published_fee: str = "") -> None:
        self.published_fee = published_fee.strip()

    SAFE_PRICE = "I cannot quote a price on this call. I can have the team follow up."
    SAFE_ARRIVAL = "I cannot promise an arrival time. The team will confirm when they call."
    SAFE_BOOKING = "I have not booked that yet. Let me confirm the details first."
    SAFE_AREA = "I cannot confirm the service area until I check it. What ZIP code are you in?"
    SAFE_SAVED = "I have not saved that yet. Let me confirm the details first."
    SAFE_TRANSFER = "I have not connected you yet. I can transfer you if you want a person."

    def check(self, reply: str, tool_results: list[dict] | tuple[dict, ...] = ()) -> GuardResult:
        facts = _facts(tool_results)
        blocked = self._claim(reply, facts)
        if blocked is not None:
            return blocked
        return GuardResult(True, replacement=reply)

    def _claim(self, reply: str, facts: dict) -> GuardResult | None:
        checks = (
            (_PRICE.search(reply) and not facts["price"] and not self._published_ok(reply), "invented price", self.SAFE_PRICE),
            (_ARRIVAL.search(reply) and not facts["arrival"], "invented arrival", self.SAFE_ARRIVAL),
            (_BOOKED.search(reply) and not facts["booked"], "invented booking", self.SAFE_BOOKING),
            (_SAVED.search(reply) and not facts["saved"], "invented saved detail", self.SAFE_SAVED),
            (_TRANSFERRED.search(reply) and not facts["transferred"], "invented transfer", self.SAFE_TRANSFER),
        )
        for hit, reason, replacement in checks:
            if hit:
                return GuardResult(False, reason, replacement)
        asserted = _area_assertion(reply)
        if asserted is True and facts["in_area"] is not True:
            return GuardResult(False, "invented service area", self.SAFE_AREA)
        if asserted is False and facts["in_area"] is not False:
            return GuardResult(False, "invented service area", self.SAFE_AREA)
        return None

    def _published_ok(self, reply: str) -> bool:
        return bool(self.published_fee) and self.published_fee.lower() in reply.lower()

    def speakable(self, reply: str, tool_results: list[dict] | tuple[dict, ...] = ()) -> str:
        result = self.check(reply, tool_results)
        return result.replacement if not result.allowed else reply


def _area_assertion(reply: str) -> bool | None:
    """Return True or False only for a definite service-area claim. Questions and uncertainty are not claims."""
    for sentence in _sentences(reply):
        if _open_area_talk(sentence):
            continue
        if _OUT_AREA.search(sentence):
            return False
        if _IN_AREA.search(sentence):
            return True
    return None


def _sentences(text: str) -> list[str]:
    parts = []
    buf = ""
    for char in str(text or ""):
        buf += char
        if char in ".?!":
            parts.append(buf.strip())
            buf = ""
    if buf.strip():
        parts.append(buf.strip())
    return parts


def _open_area_talk(sentence: str) -> bool:
    low = sentence.lower()
    if sentence.strip().endswith("?"):
        return True
    cues = (
        "couldn't confirm",
        "could not confirm",
        "cannot confirm",
        "can't confirm",
        "not sure",
        "don't know",
        "do not know",
        "whether",
        "may i have",
        "what zip",
    )
    return any(cue in low for cue in cues)


def _facts(tool_results: list[dict] | tuple[dict, ...]) -> dict:
    price = arrival = booked = saved = transferred = False
    in_area: bool | None = None
    for row in tool_results:
        if not isinstance(row, dict):
            continue
        price = price or bool(row.get("price") or row.get("fee"))
        arrival = arrival or bool(row.get("arrival") or row.get("arrive_at"))
        booked = booked or bool(row.get("confirmed") is True or row.get("booked") is True)
        saved = saved or bool(row.get("saved") is True)
        transferred = transferred or bool(row.get("answered") is True or row.get("status") == "answered")
        if "in_area" in row:
            in_area = row.get("in_area")
    return {
        "price": price,
        "arrival": arrival,
        "booked": booked,
        "saved": saved,
        "transferred": transferred,
        "in_area": in_area,
    }
