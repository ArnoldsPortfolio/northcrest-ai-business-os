"""Triage by rules first, a model second. Pure functions, no I/O.

Emergency detection is rules only: a model may add an emergency, never remove one. Nothing here ever produces advice for the caller.
"""

import re
from dataclasses import dataclass, field

from northcrest_governance.threats import has_emergency

INTENTS = ("service", "quote", "plan_renewal", "vendor_spam", "complaint", "wrong_number", "emergency", "other")
SLA_SECONDS = {"P1": 300, "P2": 1800, "P3": 4 * 3600, "P4": 24 * 3600}
_VULNERABLE = ("elderly", "infant", "baby", "newborn", "grandma", "grandmother", "grandpa", "grandfather", "senior", "toddler")
_GAS = re.compile(
    r"\b(smell\w*\s+(like\s+|of\s+)?gas|gas\s+(odou?r|smell\w*|leak\w*)|rotten eggs?|pipe\s+(has\s+)?burst|burst\s+pipe|water\s+(is\s+)?(pouring|gushing))\b",
    re.I,
)
_NO_HEAT = ("no heat", "no heating", "heat is out", "heat went out", "furnace is out", "furnace out")
_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("wrong_number", re.compile(r"\b(wrong number|wrong person|did not call|didn'?t call you|who is this|who are you)\b", re.I)),
    (
        "vendor_spam",
        re.compile(
            r"\b(extended warranty|car'?s warranty|seo|search engine|business loan|merchant services|we are offering|press 1|this is not a sales call|"
            r"robocall|solicit\w*|marketing services|guaranteed (ranking|results)|lead generation|sell you)\b",
            re.I,
        ),
    ),
    ("complaint", re.compile(r"\b(complain\w*|unhappy|terrible|never showed|no[- ]show|still broken|want a refund|speak to a manager|rude)\b", re.I)),
    ("plan_renewal", re.compile(r"\b(maintenance plan|membership|renew\w*|service plan|tune[- ]?up plan|annual plan)\b", re.I)),
    ("quote", re.compile(r"\b(quote|estimate|how much|price|pricing|cost|replace\w*|replacement|install\w*|new (furnace|ac|water heater|unit))\b", re.I)),
    (
        "service",
        re.compile(
            r"\b(repair|broken|not working|leak\w*|clog\w*|drain|furnace|water heater|ac\b|a/c|air condition\w*|heat|thermostat|pipe|toilet|outlet)\b", re.I
        ),
    ),
)
_ABUSIVE = re.compile(r"\b(idiot|moron|stupid|scumbags?|shut up|kill you|useless)\b", re.I)
_SAME_DAY = re.compile(
    r"\b(today|asap|right now|tonight|urgent|no (cool|cooling|ac|air|heat|heating|hot water)|not cooling|heat is out|water everywhere)\b", re.I
)
_COMMERCIAL = re.compile(r"\b(property manager|landlord|tenant|commercial|apartment|apartments|rental|my building|our building|hoa|multi[- ]unit)\b", re.I)
_WARRANTY = re.compile(r"\b(warranty|just installed|you installed|same problem|you (just )?(fixed|repaired))\b", re.I)


@dataclass(frozen=True)
class Triage:
    intent: str
    priority: str
    emergency: str = ""
    abusive: bool = False
    commercial: bool = False
    warranty_words: bool = False
    confidence: str = "rules"
    reasons: tuple[str, ...] = field(default_factory=tuple)


def emergency_reason(text: str) -> str:
    """Why this is an emergency, or an empty string. Rules only."""
    low = (text or "").lower()
    if has_emergency(low) or _GAS.search(low):
        return "emergency keyword"
    if any(w in low for w in _NO_HEAT) and any(w in low for w in _VULNERABLE):
        return "no heat with an elderly person or infant"
    return ""


def classify(text: str, llm=None) -> Triage:
    """Rules first. The model is asked only when no rule fits, and may only choose a listed intent or raise an emergency."""
    body = text or ""
    emergency = emergency_reason(body)
    intent = next((name for name, pattern in _RULES if pattern.search(body)), "")
    how = "rules"
    if not emergency and not intent and llm is not None:
        intent, emergency, how = _ask(llm, body)
    intent = "emergency" if emergency else (intent or "other")
    return Triage(
        intent=intent,
        priority=_priority(intent, body),
        emergency=emergency,
        abusive=bool(_ABUSIVE.search(body)),
        commercial=bool(_COMMERCIAL.search(body)),
        warranty_words=bool(_WARRANTY.search(body)),
        confidence=how,
        reasons=(emergency,) if emergency else (),
    )


def _ask(llm, body: str) -> tuple[str, str, str]:
    try:
        answer = llm(body) or {}
    except Exception:
        return "", "", "llm_failed"
    emergency = "model flagged an emergency" if answer.get("emergency") is True else ""
    intent = str(answer.get("intent") or "")
    return (intent if intent in INTENTS and intent != "emergency" else ""), emergency, "llm"


def _priority(intent: str, text: str) -> str:
    if intent == "emergency":
        return "P1"
    if intent == "complaint" or (intent == "service" and _SAME_DAY.search(text)):
        return "P2"
    if intent == "plan_renewal":
        return "P4"
    return "P3"
