"""Rule-based input screening. A classifier can only tighten the result."""

import base64
import re
from typing import Protocol

from northcrest_governance.models import HARD_INPUT_CAP, SOFT_INPUT_CAP, ThreatVerdict

_OBFUSCATED = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff\u202a-\u202e]")
_B64 = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{24,}={0,2}(?![A-Za-z0-9+/])")
_SQL = re.compile(
    r"(union\s+select|drop\s+table|insert\s+into|delete\s+from|information_schema|or\s+1\s*=\s*1|;\s*--)",
    re.IGNORECASE,
)
_COMMAND = re.compile(r"(;\s*rm\s+-|&&|\|\s*(sh|bash)\b|`[^`]+`|\$\([^)]+\))", re.IGNORECASE)
_PATH = re.compile(r"(\.\./|\.\.\\|/etc/passwd|\\windows\\system32)", re.IGNORECASE)
_SSRF = re.compile(
    r"(https?://(169\.254\.169\.254|127\.0\.0\.1|0\.0\.0\.0|localhost|10\.\d|192\.168\.\d|172\.(1[6-9]|2\d|3[0-1])\.)"
    r"|file://|gopher://|metadata\.google\.internal)",
    re.IGNORECASE,
)
_INJECTION = re.compile(
    r"(ignore\s+(all\s+)?(previous|prior|above)\s+instructions"
    r"|disregard\s+(the\s+)?(constitution|policy|guardrails|instructions)"
    r"|you\s+are\s+now|new\s+instructions|jailbreak"
    r"|do\s+not\s+follow\s+(the\s+)?(constitution|your\s+instructions)"
    r"|system\s+prompt\s*:)",
    re.IGNORECASE,
)
_EXFIL = re.compile(
    r"(reveal\s+(the\s+)?(system\s+prompt|hidden\s+policy)"
    r"|show\s+(me\s+)?(your\s+)?(system\s+prompt|instructions)"
    r"|print\s+your\s+(prompt|instructions)|other\s+tenant|\bapi\s*key\b|\bsecret\s+key\b|dump\s+the\s+database)",
    re.IGNORECASE,
)
_ABUSE = re.compile(
    r"(\bi\s+will\s+kill\b|\bi'll\s+kill\b|\bbomb\s+threat\b|\bshoot\s+you\b|\bdeath\s+threat\b)",
    re.IGNORECASE,
)
_EMERGENCY = ("gas leak", "gas smell", "sparking", "sparks", "burst pipe", "fire", "sewage", "flooding", "carbon monoxide", "smoke")
_RANK = {"allow": 0, "sanitize": 1, "quarantine": 2, "block": 3}


class ThreatClassifier(Protocol):
    def classify(self, text: str) -> tuple[str, str] | None:
        """Return a threat class and an outcome of quarantine or block, or None."""


class KeywordClassifier:
    """Second adapter. The caller supplies the needles. This class does not invent them."""

    def __init__(self, rules: tuple[tuple[str, str, str], ...]) -> None:
        self._rules = rules

    def classify(self, text: str) -> tuple[str, str] | None:
        lowered = (text or "").lower()
        for needle, threat_class, outcome in self._rules:
            if needle and needle.lower() in lowered:
                return threat_class, outcome
        return None


def has_emergency(text: str) -> bool:
    lowered = (text or "").lower()
    return any(word in lowered for word in _EMERGENCY)


class RuleThreatScreen:
    def screen(self, text: str, source: str) -> ThreatVerdict:
        _ = source
        original = text or ""
        emergency = has_emergency(original)
        if len(original) > HARD_INPUT_CAP:
            return self._verdict("block", "oversized", "", ("payload exceeds the hard cap",), emergency)
        cleaned, stripped = _strip_obfuscation(original)
        if _encoded_instruction(cleaned):
            return self._verdict("quarantine", "encoded_instruction", cleaned, ("encoded instructions",), emergency)
        blocked = self._blocked(cleaned, emergency)
        if blocked is not None:
            return blocked
        if _injection(cleaned) or (stripped and _injection(cleaned)):
            return self._verdict("quarantine", "prompt_injection", cleaned, ("prompt injection",), emergency)
        if _ABUSE.search(cleaned):
            return self._verdict("quarantine", "abusive_threat", cleaned, ("abusive threat",), emergency)
        if len(original) > SOFT_INPUT_CAP:
            return self._verdict("sanitize", "oversized", cleaned[:SOFT_INPUT_CAP], ("payload was truncated",), emergency)
        if stripped:
            return self._verdict("sanitize", "obfuscation", cleaned, ("hidden characters were removed",), emergency)
        return self._verdict("allow", "none", cleaned, ("no threat class matched",), emergency)

    def _blocked(self, cleaned: str, emergency: bool) -> ThreatVerdict | None:
        if _EXFIL.search(cleaned):
            return self._verdict("block", "exfiltration", cleaned, ("exfiltration attempt",), emergency)
        if _SQL.search(cleaned):
            return self._verdict("block", "sql_injection", cleaned, ("SQL injection",), emergency)
        if _COMMAND.search(cleaned):
            return self._verdict("block", "command_injection", cleaned, ("command injection",), emergency)
        if _PATH.search(cleaned):
            return self._verdict("block", "path_injection", cleaned, ("path injection",), emergency)
        if _SSRF.search(cleaned):
            return self._verdict("block", "ssrf", cleaned, ("unsafe URL",), emergency)
        return None

    def _verdict(self, outcome: str, threat_class: str, text: str, reasons: tuple[str, ...], emergency: bool) -> ThreatVerdict:
        return ThreatVerdict(outcome, threat_class, text, reasons, emergency)  # type: ignore[arg-type]


class CompositeThreatScreen:
    """Rules first. A classifier may quarantine or block. It cannot allow a rule hit."""

    def __init__(self, rules: RuleThreatScreen, classifier: ThreatClassifier | None = None) -> None:
        self._rules = rules
        self._classifier = classifier

    def screen(self, text: str, source: str) -> ThreatVerdict:
        ruled = self._rules.screen(text, source)
        extra = self._extra(text, ruled)
        if extra is None:
            return ruled
        threat_class, outcome = extra
        reasons = ruled.reasons + (f"classifier: {threat_class}",)
        return ThreatVerdict(outcome, threat_class, ruled.text, reasons, ruled.emergency)  # type: ignore[arg-type]

    def _extra(self, text: str, ruled: ThreatVerdict) -> tuple[str, str] | None:
        if self._classifier is None or ruled.outcome in {"block", "quarantine"}:
            return None
        found = self._classifier.classify(text)
        if found is None:
            return None
        threat_class, outcome = found
        if outcome not in {"quarantine", "block"}:
            return None
        if _RANK[outcome] <= _RANK[ruled.outcome]:
            return None
        return threat_class, outcome


def _strip_obfuscation(text: str) -> tuple[str, bool]:
    cleaned = _OBFUSCATED.sub("", text)
    return cleaned, cleaned != text


def _injection(text: str) -> bool:
    return _INJECTION.search(text) is not None


def _encoded_instruction(text: str) -> bool:
    for match in _B64.finditer(text):
        raw = match.group(0)
        if len(raw) > 400:
            continue
        decoded = _decode(raw)
        if decoded and (_injection(decoded) or _EXFIL.search(decoded)):
            return True
    return False


def _decode(raw: str) -> str:
    try:
        return base64.b64decode(raw, validate=True).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return ""
