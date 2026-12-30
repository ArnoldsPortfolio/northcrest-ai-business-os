"""Reading customer text, and the flags that keep a human in the loop. Pure functions, no I/O."""

import re

_COMPETITOR_WORDS = "|".join(
    (
        "other (company|guys|contractor)",
        "another (company|quote|contractor)",
        "competitor|cheaper|price match|lower quote|quoted me",
        "beat (their|that|this) (price|quote)",
    )
)
COMPETITOR = re.compile(rf"\b({_COMPETITOR_WORDS})\b", re.I)
DISCOUNT_ASK = re.compile(r"\b(discount|knock (something )?off|take (some|\d+\s?%|\$\d+) off|better price|deal on|cash price)\b", re.I)
YES = re.compile(r"\b(yes|approve|approved|accept|go ahead|let'?s do it|do it)\b", re.I)
AMOUNT = re.compile(r"\$?\s?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?")
STATUS_LABEL = {
    "draft": "Draft",
    "awaiting_approval": "Waiting for approval",
    "sent": "Sent",
    "opened": "Opened by customer",
    "accepted": "Accepted",
    "declined": "Declined",
    "expired": "Expired",
    "superseded": "Replaced by a newer version",
    "canceled": "Canceled",
}
OPEN_STATUSES = ("sent", "opened")


def amounts_in(text: str) -> list[float]:
    """Every dollar amount written in the text, as numbers."""
    found = []
    for whole, cents in AMOUNT.findall(text or ""):
        found.append(float(whole.replace(",", "") + ("." + cents if cents else "")))
    return found


def classify_message(text: str) -> str:
    """competitor, discount, or other. Competitor wins: those get a human salesperson and nothing automatic."""
    if COMPETITOR.search(text or ""):
        return "competitor"
    return "discount" if DISCOUNT_ASK.search(text or "") else "other"


def explicit_approval(text: str, total: float) -> bool:
    """A yes plus the exact total. A bare "ok", a yes with a different number, or a number alone is not approval."""
    return bool(YES.search(text or "")) and any(abs(a - total) < 0.005 for a in amounts_in(text))


def money_text(value: float) -> str:
    return f"${value:,.2f}"
