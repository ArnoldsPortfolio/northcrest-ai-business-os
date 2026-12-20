"""Tighten a finished assistant reply: money as dollars, no filler, guided follow-ups."""

import re

_OPENERS = re.compile(
    r"^(here is the snapshot for you:|here's the snapshot for you:|here is the snapshot:|"
    r"here's your quick snapshot:|here is your quick snapshot:|here's your snapshot:|here is your snapshot:)\s*",
    re.I,
)
_RECAP = re.compile(
    r"^(you have|there are|open leads|revenue is|the snapshot shows).{0,80}$",
    re.I,
)
_CLOSERS = re.compile(
    r"\s*(let me know how you(?:'d| would)? like to proceed(?: next)?\.?"
    r"|let me know how you want to proceed(?: next)?\.?"
    r"|let me know if[^.?!]*[.?!]?"
    r"|please provide any additional details[^.]*\.?"
    r"|feel free to[^.]*\.?"
    r"|if you need anything else[^.]*\.?)\s*$",
    re.I,
)
_MONEY_HEADER = re.compile(r"revenue|amount|total|balance|price|goal|owed|sales|cost|spend|expense|mrr|ad spend", re.I)
_COUNT_METRIC = re.compile(
    r"\b(leads?|invoices?|tasks?|jobs?|callbacks?|appointments?|inventory|quotes?|customers?|reviews?|count|open)\b",
    re.I,
)
_BARE_NUMBER = re.compile(r"^-?\d+(?:\.\d+)?$")
_TABLE_ROW = re.compile(r"^\|(.+)\|$")


def polish_reply(text: str) -> str:
    cleaned = _OPENERS.sub("", (text or "").strip())
    cleaned = _strip_closers(cleaned)
    cleaned = _drop_table_recap(cleaned)
    cleaned = format_currency(cleaned)
    return cleaned or (text or "").strip()


def _drop_table_recap(text: str) -> str:
    """Keep the snapshot table. Drop a one-line prose recap that only repeats it."""
    lines = [line for line in text.splitlines()]
    if not any(line.strip().startswith("|") for line in lines):
        return text
    kept = [line for line in lines if not (line.strip() and not line.strip().startswith("|") and _RECAP.match(line.strip()))]
    return "\n".join(kept).strip()


def _strip_closers(text: str) -> str:
    cleaned = text
    for _ in range(3):
        nxt = _CLOSERS.sub("", cleaned).strip()
        if nxt == cleaned:
            break
        cleaned = nxt
    return cleaned


def format_currency(text: str) -> str:
    lines = text.splitlines()
    header: list[str] = []
    out: list[str] = []
    for index, line in enumerate(lines):
        row = _cells(line)
        if row is None:
            header = []
            out.append(line)
            continue
        nxt = lines[index + 1] if index + 1 < len(lines) else ""
        if not header and _cells(nxt) is not None and set("".join(_cells(nxt) or [])) <= set("-: "):
            header = row
            out.append(line)
            continue
        if header:
            out.append(_format_row(header, row))
            continue
        out.append(line)
    return "\n".join(out)


def _cells(line: str) -> list[str] | None:
    match = _TABLE_ROW.match(line.strip())
    if match is None:
        return None
    return [cell.strip() for cell in match.group(1).split("|")]


def is_money_cell(header: str, metric: str) -> bool:
    """True only for genuine money rows. Counts stay plain integers."""
    label = (header or "").strip()
    name = (metric or "").strip()
    if _COUNT_METRIC.search(name) and not _MONEY_HEADER.search(name):
        return False
    if re.fullmatch(r"value", label, re.I):
        return bool(_MONEY_HEADER.search(name))
    return bool(_MONEY_HEADER.search(label) or _MONEY_HEADER.search(name))


def _format_row(header: list[str], row: list[str]) -> str:
    cells = []
    metric = row[0] if row else ""
    for index, cell in enumerate(row):
        label = header[index] if index < len(header) else ""
        money_col = is_money_cell(label, metric)
        cells.append(_as_money(cell) if money_col and _BARE_NUMBER.match(cell) else cell)
    return "| " + " | ".join(cells) + " |"


def _as_money(cell: str) -> str:
    value = float(cell)
    if value.is_integer():
        return f"${int(value):,}"
    return f"${value:,.2f}"
