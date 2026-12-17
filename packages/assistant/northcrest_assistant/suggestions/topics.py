"""What the conversation is about, so next steps follow it instead of a fixed list."""

_TOPICS: dict[str, tuple[str, ...]] = {
    "quote_needs_review": ("quote", "estimate", "proposal", "approval", "pricing", "price"),
    "invoice_unpaid": ("invoice", "unpaid", "balance", "payment", "paid", "collect", "owe", "overdue"),
    "escalation_open": ("escalat", "complaint", "angry", "upset", "problem", "urgent", "refund"),
    "lead_open": ("lead", "prospect", "call back", "callback", "follow up", "follow-up", "new customer", "sales"),
}
_RECENT = 4


def recent_text(history: list[dict[str, str]]) -> str:
    """The last few lines of the chat, lower-cased. Newer lines count when counting hits."""
    return "\n".join(str(item.get("content") or "") for item in history[-_RECENT:]).lower()


def topic_hits(context: str) -> dict[str, int]:
    """How many topic words each rule's topic has in the recent chat. Rules with no hit are absent."""
    text = context.lower()
    hits = {key: sum(text.count(word) for word in words) for key, words in _TOPICS.items()}
    return {key: count for key, count in hits.items() if count > 0}
