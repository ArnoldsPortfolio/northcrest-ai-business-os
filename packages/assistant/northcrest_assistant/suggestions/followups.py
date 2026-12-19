"""Next steps written from the conversation itself. One short model call after the reply."""

import json
import re
from collections.abc import Iterable

from northcrest_assistant.plain_text import NO_PLEASE_RULE

_ASK = (
    "You write the next three things the owner could ask for, based on this chat. "
    "Each must be specific to what was just discussed, doable by reading the desk (no sending, no price changes, no money moves), "
    "and phrased as a short command the owner would tap, starting with a verb, under 8 words "
    "(for example: Send an invoice, List overdue quotes, Draft a follow-up text). Never a question or a single word. "
    'Reply with only JSON: [{"title": "...", "reason": "one short sentence on why it follows"}] with exactly 3 items. '
    "Never repeat a task already asked."
    f" {NO_PLEASE_RULE}"
)
_LIMIT = 3
_TITLE_MAX = 80
_REASON_MAX = 160


def build_messages(history: list[dict[str, str]], owner_text: str, reply: str) -> list[dict[str, str]]:
    lines = [f"{item.get('role', 'user')}: {item.get('content', '')}" for item in history[-4:]]
    lines += [f"owner: {owner_text}", f"assistant: {reply}"]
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
        title = str(item.get("title") or "").strip()[:_TITLE_MAX] if isinstance(item, dict) else ""
        if not title or title.lower() in seen:
            continue
        seen.add(title.lower())
        found.append({"title": title, "reason": str(item.get("reason") or "").strip()[:_REASON_MAX]})
    return found[:_LIMIT]


def present(items: list[dict[str, str]], thread_id: str) -> list[dict]:
    """Same public shape as a stored suggestion. These are not stored."""
    return [
        {
            "id": "",
            "title": item["title"],
            "reason": item["reason"],
            "action_kind": "follow_up",
            "gate_kind": "none",
            "money_impact_amount": None,
            "status": "proposed",
            "score": "0.000",
            "dedupe_key": f"chat:{thread_id}:{re.sub(r'[^a-z0-9]+', '-', item['title'].lower()).strip('-')}",
            "prompt": item["title"],
        }
        for item in items
    ]
