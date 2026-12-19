"""House style for replies: no divider lines between paragraphs. Dashes inside sentences are fine."""

import re
from collections.abc import Iterator

NO_PLEASE_RULE = "Never use the word 'please' in anything you write or say. Ask or instruct directly instead."
TONE_RULE = (
    "Tone: casually professional. Sound like a sharp, friendly colleague: warm, plain, direct, and confident. "
    "Use everyday words and contractions, keep sentences short, and get to the point. "
    "No stiff corporate phrasing, no filler openers like 'Certainly!' or 'Great question', no slang, and no emojis. "
    "Stay accurate and respectful, and keep numbers and facts exact. "
    f"{NO_PLEASE_RULE}"
)
STYLE_RULE = (
    f"{TONE_RULE} Style: never separate paragraphs or sections with divider lines made of dashes or rules, such as ---, ———, ⸻, ***, or ___. "
    "Use a blank line or a short heading instead. Dashes inside a sentence are fine."
)
_DIVIDER = re.compile(r"\s*(?:(?:-\s*){3,}|(?:[*_=]\s*){3,}|(?:[\u2014\u2013\u2015\u2E3B]\s*)+)")
_ONLY_RULE_CHARS = re.compile(r"[\s\-*_=\u2014\u2013\u2015\u2E3B]*")


def is_divider(line: str) -> bool:
    """A whole line that is only a rule: '---', '- - -', '***', '———', '⸻'."""
    return _DIVIDER.fullmatch(line.rstrip("\r\n")) is not None


def strip_dividers(text: str) -> str:
    return "".join(line for line in text.splitlines(keepends=True) if not is_divider(line))


class _Filter:
    """Line by line. A line that might still turn into a divider is held until it is known."""

    def __init__(self) -> None:
        self.held = ""
        self.at_start = True

    def feed(self, piece: str) -> str:
        out = ""
        for seg in (self.held + piece).splitlines(keepends=True):
            self.held = ""
            out += self._segment(seg)
        return out

    def _segment(self, seg: str) -> str:
        if not self.at_start:
            self.at_start = seg.endswith("\n")
            return seg
        if seg.endswith("\n"):
            return "" if is_divider(seg) else seg
        if _ONLY_RULE_CHARS.fullmatch(seg):
            self.held = seg
            return ""
        self.at_start = False
        return seg

    def flush(self) -> str:
        held, self.held = self.held, ""
        return "" if is_divider(held) else held


def strip_dividers_stream(parts: Iterator[str | dict]) -> Iterator[str | dict]:
    """Streamed text, with divider lines dropped. Non-text items pass straight through."""
    state = _Filter()
    for part in parts:
        if isinstance(part, str):
            out = state.feed(part)
        else:
            out = state.flush()
        if out:
            yield out
        if not isinstance(part, str):
            yield part
    tail = state.flush()
    if tail:
        yield tail
