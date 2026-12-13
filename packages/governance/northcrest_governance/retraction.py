"""Compensating actions that exist in this product. Anything else is unretractable."""

_COMPENSATE = {
    "book_slot": "cancel_booking",
    "hold_slot": "cancel_booking",
    "send_sms": "cancel_queued_message",
    "send_email": "cancel_queued_message",
    "queue_message": "cancel_queued_message",
    "send_payment_link": "cancel_queued_message",
    "draft_quote": "void_draft_quote",
}


class RetractionPlan:
    def compensating_kind(self, action_kind: str) -> str:
        return _COMPENSATE.get(action_kind, "")
