"""Tighten a finished assistant reply: money as dollars, no filler, guided follow-ups."""

import re

_OPENERS = re.compile(
    r"^(here is the snapshot for you:|here's the snapshot for you:|here is the snapshot:)\s*",
    re.I,
)
_CLOSERS = re.compile(
    r"\s*(let me know how you want to proceed(?: next)?\.?|please provide any additional details[^.]*\.?)\s*$",
    re.I,
)
_MONEY_HEADER = re.compile(r"revenue|amount|total|balance|price|goal|owed|sales|cost|value", re.I)
_BARE_NUMBER = re.compile(r"^-?\d+(?:\.\d+)?$")
_TABLE_ROW = re.compile(r"^\|(.+)\|$")


def polish_reply(text: str) -> str:
    cleaned = _OPENERS.sub("", (text or "").strip())
    cleaned = _CLOSERS.sub("", cleaned).strip()
    cleaned = format_currency(cleaned)
    return cleaned or (text or "").strip()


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


def _format_row(header: list[str], row: list[str]) -> str:
    cells = []
    for index, cell in enumerate(row):
        label = header[index] if index < len(header) else ""
        metric = row[0] if row else ""
        money_col = bool(_MONEY_HEADER.search(label) or _MONEY_HEADER.search(metric))
        cells.append(_as_money(cell) if money_col and _BARE_NUMBER.match(cell) else cell)
    return "| " + " | ".join(cells) + " |"


def _as_money(cell: str) -> str:
    value = float(cell)
    if value.is_integer():
        return f"${int(value):,}"
    return f"${value:,.2f}"
