"""Which fleet node is which governed action. Unknown nodes stay read-only names."""

_KINDS = {
    "send_reply_within_60s": "send_sms",
    "retry_x3_backoff_then_email": "send_email",
    "send_nudge_log_touch": "send_sms",
    "ack_source_under_1s_queue": "queue_message",
    "hold_slot_under_db_lock": "book_slot",
    "release_hold_re_offer_slots": "cancel_booking",
    "draft_lines_catalog_sku_qty": "draft_quote",
    "send_retry_link_offer_other": "send_payment_link",
}


def action_kind_for(node_id: str) -> str:
    return _KINDS.get(node_id, node_id)
