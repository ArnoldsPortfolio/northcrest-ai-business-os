"""What the owner asked for, including typos. Used to stop unrequested quote or invoice drafts."""

import re

from northcrest_assistant.spelling import normalize

_QUOTE_ASK = re.compile(
    r"\b((draft|create|make|write|prepare|save|send|build)\b.{0,28}\bquotes?\b|\bquotes?\b.{0,16}\b(for|draft|please))\b",
    re.I,
)
_TASK_ASK = re.compile(r"\b(task|follow[\s-]?up|remind|reminder|todo|to[\s-]?do)\b", re.I)
_QUOTE_AS_ERRAND = re.compile(r"\bto (send|give|write|prepare|draft)\b.{0,24}\bquotes?\b", re.I)
_INVOICE_ASK = re.compile(r"\b((draft|create|make|write|prepare|save|send)\b.{0,28}\binvoices?\b|\binvoices?\b)", re.I)
_YES = re.compile(r"^\s*(yes|yep|yeah|ok|okay|confirm|do it|go ahead|save it|draft it)\b", re.I)
_NO = re.compile(r"^\s*(no|nope|cancel|stop|don't|do not|leave it)\b", re.I)
_CONFIRM_ASK = re.compile(
    r"(confirm to proceed|shall i|should i|want me to|do you want me to|ready for me to|yes or no)\b",
    re.I,
)


def cleaned(text: str) -> str:
    return normalize(text or "")


def wants_quote(text: str) -> bool:
    """True when the owner asked to draft or send a quote, not merely mentioned one inside a task."""
    blob = cleaned(text)
    asked_task = bool(_TASK_ASK.search(blob))
    mentioned = bool(re.search(r"\bquotes?\b", blob))
    if asked_task and mentioned and (_QUOTE_AS_ERRAND.search(blob) or not re.search(r"\b(draft|create|write|prepare)\b.{0,16}\bquotes?\b", blob)):
        return False
    return bool(_QUOTE_ASK.search(blob) or (mentioned and not asked_task))


def quote_is_unrequested(text: str) -> bool:
    blob = cleaned(text)
    if wants_quote(blob):
        return False
    return bool(_TASK_ASK.search(blob) and re.search(r"\bquotes?\b", blob))


def wants_invoice(text: str) -> bool:
    return bool(_INVOICE_ASK.search(cleaned(text)))


def is_yes(text: str) -> bool:
    return bool(_YES.search(cleaned(text)))


def is_no(text: str) -> bool:
    return bool(_NO.search(cleaned(text)))


def asks_confirm(text: str) -> bool:
    """True only for a binary Yes/No confirmation. Open-ended and A-or-B questions stay false."""
    blob = text or ""
    if _choice_or_open(blob):
        return False
    if _CONFIRM_ASK.search(blob) or (re.search(r"\bconfirm\b", blob, re.I) and "?" in blob):
        return True
    if re.search(r"\bsave it now\?", blob, re.I):
        return True
    return bool(re.search(r"\bcreate\b.{0,80}\binvoice\b.+\?", blob, re.I))


def _choice_or_open(text: str) -> bool:
    if re.search(r"\byes or no\b", text, re.I):
        return False
    if re.search(r"\bor\b.+\?", text, re.I):
        return True
    return bool(re.search(r"\b(who|what|which|where|when|how)\b.+\?", text, re.I))
