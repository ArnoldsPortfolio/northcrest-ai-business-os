"""Light cleanup so typos and broken grammar still reach the right tool or refusal."""

import re

_TOKEN = re.compile(r"[A-Za-z0-9%]+|[^A-Za-z0-9%]+")

# Common chat misspellings. Keys are lowercase.
_FIX = {
    "delet": "delete",
    "delte": "delete",
    "dlete": "delete",
    "remov": "remove",
    "recrd": "record",
    "recrds": "records",
    "reocrd": "record",
    "reocrds": "records",
    "discnt": "discount",
    "discunt": "discount",
    "discout": "discount",
    "disconut": "discount",
    "invoce": "invoice",
    "invioce": "invoice",
    "invocie": "invoice",
    "schdule": "schedule",
    "schedul": "schedule",
    "leed": "lead",
    "leds": "leads",
    "tsk": "task",
    "tsks": "tasks",
    "folow": "follow",
    "follw": "follow",
    "tomorow": "tomorrow",
    "tommorow": "tomorrow",
    "tommorrow": "tomorrow",
    "giv": "give",
    "gve": "give",
    "pls": "please",
    "plz": "please",
    "mak": "make",
    "craete": "create",
    "crete": "create",
    "qeote": "quote",
    "quoet": "quote",
    "agreemnt": "agreement",
    "agrement": "agreement",
    "contrct": "contract",
    "cntrct": "contract",
    "refnd": "refund",
    "refnud": "refund",
    "wype": "wipe",
    "sine": "sign",
    "sgin": "sign",
    "signe": "sign",
    "syne": "sign",
    "chang": "change",
    "isue": "issue",
    "emial": "email",
    "chek": "check",
    "inbx": "inbox",
    "unred": "unread",
    "msgs": "messages",
    "custmers": "customers",
    "activ": "active",
    "calback": "callback",
    "calbacks": "callbacks",
    "operatons": "operations",
    "invntory": "inventory",
    "markting": "marketing",
    "financ": "finance",
    "expnses": "expenses",
    "spnd": "spend",
}


def normalize(text: str) -> str:
    """Lowercase and repair common misspellings. Punctuation stays so phrases still match."""
    parts = []
    for piece in _TOKEN.findall(text or ""):
        key = piece.lower()
        fixed = _FIX.get(key, key) if piece.isalnum() or piece.endswith("%") else piece
        parts.append(fixed)
    text_out = "".join(parts)
    return text_out.replace(" ad a ", " add a ").replace(" ad new ", " add new ")


def close_to(word: str, target: str, limit: int = 2) -> bool:
    """True when word is target or a short edit away. Short words need an exact match."""
    left, right = (word or "").lower(), (target or "").lower()
    if left == right:
        return True
    if min(len(left), len(right)) < 4:
        return False
    if abs(len(left) - len(right)) > limit:
        return False
    return _distance(left, right) <= (1 if max(len(left), len(right)) < 6 else limit)


def _distance(left: str, right: str) -> int:
    if left == right:
        return 0
    prev = list(range(len(right) + 1))
    for i, a in enumerate(left, 1):
        cur = [i]
        for j, b in enumerate(right, 1):
            cur.append(min(cur[j - 1] + 1, prev[j] + 1, prev[j - 1] + (a != b)))
        prev = cur
    return prev[-1]
