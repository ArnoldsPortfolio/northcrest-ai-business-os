"""Park a planned action in the approvals list when the policy says a person must say yes first."""

from datetime import datetime, timezone

from northcrest_assistant import actions, desk_intake
from northcrest_assistant.approval_policy import hold_reason, rule_covers

_WAITING = "It is waiting in Approvals for a person to say yes. It is not saved yet. Tell the owner it is waiting there."


def hold_for_approval(store, rules, name: str, arguments: dict, user_id: str, thread_id: str) -> dict | None:
    """None means the action may run now. Otherwise it was queued, and the dict is what the model is told."""
    if name != "create_quote":
        return None
    fields, reason = desk_intake.clean_quote(arguments)
    if reason:
        return None  # The normal path reports what is wrong with the draft.
    total = fields["total"]
    why = hold_reason(name, total)
    if not why or rule_covers(name, total, rules.rules()):
        return None
    kept = actions.clean(name, arguments, datetime.now(timezone.utc))
    if kept is None:
        return None
    store.insert(thread_id or None, name, kept, actions.summary(name, kept), user_id or None)
    return {"pending_approval": True, "saved": False, "total": str(total), "reason": why, "note": _WAITING}
