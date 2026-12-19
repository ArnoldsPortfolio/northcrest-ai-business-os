"""Plain rules that suggest a priority, whether a reply is needed, and a follow-up draft. No model call, so every flag has a written reason."""

import re

_DAYS = "monday|tuesday|wednesday|thursday|friday|saturday|sunday"
_DEADLINE = re.compile(
    rf"\b(today|tonight|asap|urgent|right away|immediately|by ({_DAYS}|tomorrow|eod|end of day)|deadline|before ({_DAYS})|this week)\b",
    re.I,
)
_EMERGENCY = re.compile(r"\b(leak(ing)?|flood(ed|ing)?|no heat|no power|emergency|water damage|gas smell|broken|not working)\b", re.I)
_MONEY = re.compile(r"\b(dispute[d]?|refund|overdue|past due|charge[ds]?|payment|invoice|chargeback)\b", re.I)
_REQUEST = re.compile(r"(\?|\b(can you|could you|would you|please|need|send|confirm|schedule|quote|let us know|let me know)\b)", re.I)
_NO_REPLY = re.compile(r"\b(thanks?|thank you|no need to reply|fyi|for your information|heads up|all fixed|sounds good|noted)\b", re.I)

_ORDER = ["low", "normal", "high", "urgent"]


def suggest_priority(subject: str, body: str, important: bool) -> tuple[str, str]:
    """A priority and a one-line reason, from deadlines, who sent it, and what is being asked."""
    text = f"{subject}\n{body}"
    score, reasons = 1, []
    if _EMERGENCY.search(text):
        score += 2
        reasons.append("describes a problem that needs fixing now")
    if _DEADLINE.search(text):
        score += 1
        reasons.append("mentions a deadline or asks for same-day action")
    if _MONEY.search(text):
        score += 1
        reasons.append("involves money")
    if important:
        score += 1
        reasons.append("from a contact you marked important")
    if _REQUEST.search(text):
        reasons.append("asks for something")
    elif not reasons:
        score -= 1
        reasons.append("no request or deadline found")
    level = _ORDER[max(0, min(3, score))]
    return level, "Suggested: " + "; ".join(reasons) + "."


def needs_reply(body: str) -> bool:
    """Likely needs an answer: a question or a request, and not just a thank-you."""
    if _REQUEST.search(body):
        return True
    return not _NO_REPLY.search(body)


def follow_up_draft(contact_name: str, subject: str, sender_name: str) -> str:
    first = (contact_name or "there").split()[0]
    ask = "Have you had a chance to look at it? Let me know if you need anything from us."
    return f'Hi {first},\n\nI wanted to follow up on "{subject}". {ask}\n\nThanks,\n{sender_name}'


_APPROVAL = re.compile(r"\b(approv(e|al|ed)|sign[- ]off|authori[sz]e|go[- ]ahead|green light|okay to proceed|ok to proceed)\b", re.I)


def asks_for_approval(subject: str, body: str) -> bool:
    """The message asks someone to approve or sign off on something."""
    return bool(_APPROVAL.search(f"{subject}\n{body}"))
