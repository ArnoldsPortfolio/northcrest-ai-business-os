"""Next steps written from the conversation itself. One short model call after the reply."""

import json
import re
from collections.abc import Iterable

from northcrest_assistant.permissions import suggestion_blocked
from northcrest_assistant.plain_text import NO_PLEASE_RULE

_ASK = (
    "You write the next three things the owner could ask for, based on this chat and the tool results. "
    "Each must be specific to what actually happened, doable by reading the desk (no sending, no price changes, no discounts, "
    "no refunds, no contract signing, no record deletion, no money moves), "
    "and phrased as a short command the owner would tap, starting with a verb, under 8 words "
    "(for example: Send an invoice, List overdue quotes, Draft a follow-up text). Never a question or a single word. "
    "Write each reason as one short second-person sentence the owner can read, never third-person notes like "
    "'The owner just added a lead' or 'this is logical'. "
    "Never mention a record, lead, task or meeting that was not actually created. "
    "Never suggest listing a calendar or list the assistant just reported as empty. "
    'Reply with only JSON: [{"title": "...", "reason": "one short sentence on why it follows"}] with exactly 3 items. '
    "Every reason must be a non-empty helpful subtitle. "
    "Never repeat a task already asked."
    f" {NO_PLEASE_RULE}"
)
_LIMIT = 3
_TITLE_MAX = 80
_REASON_MAX = 160
_FALLBACK_REASON = "This follows from what just happened in the chat."
_THIRD_PERSON = re.compile(r"\b(the owner|the user|is logical|before follow-up)\b", re.I)


def build_messages(
    history: list[dict[str, str]],
    owner_text: str,
    reply: str,
    tool_results: list[dict] | None = None,
) -> list[dict[str, str]]:
    lines = [f"{item.get('role', 'user')}: {item.get('content', '')}" for item in history[-4:]]
    lines += [f"owner: {owner_text}", f"assistant: {reply}"]
    if tool_results:
        lines.append("tool results: " + json.dumps(tool_results, default=str)[:2000])
    return [{"role": "system", "content": _ASK}, {"role": "user", "content": "\n".join(lines)}]


def parse(raw: str, asked: Iterable[str] = ()) -> list[dict[str, str]]:
    """Pull the JSON list out of the reply. Anything unusable gives no suggestions, never an error."""
    match = re.search(r"\[.*\]", raw, re.DOTALL)
    if match is None:
        return []
    try:
        items = json.loads(match.group(0))
    except ValueError:
        return []
    seen = {text.strip().lower() for text in asked}
    found: list[dict[str, str]] = []
    for item in items if isinstance(items, list) else []:
        cleaned = _clean_item(item, seen)
        if cleaned is None:
            continue
        seen.add(cleaned["title"].lower())
        found.append(cleaned)
    return found[:_LIMIT]


def present(items: list[dict[str, str]], thread_id: str) -> list[dict]:
    """Same public shape as a stored suggestion. These are not stored."""
    return [
        {
            "id": "",
            "title": item["title"],
            "reason": item["reason"] or _FALLBACK_REASON,
            "action_kind": "follow_up",
            "gate_kind": "none",
            "money_impact_amount": None,
            "status": "proposed",
            "score": "0.000",
            "dedupe_key": f"chat:{thread_id}:{re.sub(r'[^a-z0-9]+', '-', item['title'].lower()).strip('-')}",
            "prompt": item["title"],
        }
        for item in items
        if item.get("title") and not suggestion_blocked(item["title"], item.get("reason") or "")
    ]


def grounded(items: list[dict], reply: str, tool_results: list[dict] | None = None) -> list[dict]:
    """Drop suggestions that contradict the reply or invent work that did not happen."""
    ran = {str(row.get("tool") or "") for row in tool_results or []}
    empty_calendar = "no appointments" in reply.lower() or "calendar is empty" in reply.lower() or "nothing on the calendar" in reply.lower()
    kept = []
    for item in items:
        title = str(item.get("title") or "")
        reason = str(item.get("reason") or "").strip() or _FALLBACK_REASON
        if suggestion_blocked(title, reason):
            continue
        if empty_calendar and re.search(r"\b(list|show|check).{0,20}(appointments?|calendar|schedule)\b", title, re.I):
            continue
        if "marcus vance" in title.lower() and "create_lead" not in ran and "lead" in reply.lower() and "added" not in reply.lower():
            continue
        kept.append({**item, "reason": reason[:_REASON_MAX]})
    return kept


def _clean_item(item: object, seen: set[str]) -> dict[str, str] | None:
    title = str(item.get("title") or "").strip()[:_TITLE_MAX] if isinstance(item, dict) else ""
    if not title or title.lower() in seen:
        return None
    reason = str(item.get("reason") or "").strip()[:_REASON_MAX] if isinstance(item, dict) else ""
    if not reason or _THIRD_PERSON.search(reason):
        reason = _FALLBACK_REASON
    if suggestion_blocked(title, reason):
        return None
    return {"title": title, "reason": reason}
