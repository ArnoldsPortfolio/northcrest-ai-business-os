"""House style for replies: no long dashes. A comma stands in, so the sentence still reads."""

import re
from collections.abc import Iterator

STYLE_RULE = (
    "Style: never use em dashes, en dashes, or double hyphens in a reply. "
    "Use a comma, a period, a colon, or parentheses instead, and write plain, short sentences."
)
_DASH = re.compile(r"\s*[\u2014\u2013\u2015]\s*|(?<!\|)\s+--\s+(?!\|)")


def undash(text: str) -> str:
    """Whole text: 'a — b' becomes 'a, b'."""
    return _DASH.sub(", ", text)


_TAIL = re.compile(r"[\s\-\u2014\u2013\u2015]*$")


def undash_stream(parts: Iterator[str | dict]) -> Iterator[str | dict]:
    """Streamed text. Trailing spaces and dashes wait for the next piece, so a dash split across pieces still lands cleanly."""
    buf = ""
    for part in parts:
        if not isinstance(part, str):
            if buf:
                yield undash(buf)
                buf = ""
            yield part
            continue
        buf += part
        cut = _TAIL.search(buf).start()  # type: ignore[union-attr]
        ready, buf = buf[:cut], buf[cut:]
        if ready:
            yield undash(ready)
    if buf:
        yield undash(buf)
