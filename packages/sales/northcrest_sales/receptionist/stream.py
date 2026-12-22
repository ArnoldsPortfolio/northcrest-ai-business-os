"""Hand complete sentences on as they arrive. Drop repeats before speech."""

from __future__ import annotations

from difflib import SequenceMatcher

_ENDS = ".?!"
_NEAR = 0.96


class SentenceStream:
    """Buffers streamed text and releases each new sentence once."""

    def __init__(self) -> None:
        self._buf = ""
        self._seen: list[str] = []
        self.handed: list[str] = []
        self.dropped: list[str] = []

    def feed(self, chunk: str) -> list[str]:
        self._buf += str(chunk or "")
        ready: list[str] = []
        while True:
            sentence, rest = _next_sentence(self._buf)
            if sentence is None:
                break
            self._buf = rest
            ready.extend(self._accept(sentence))
        return ready

    def finish(self) -> list[str]:
        leftover = self._buf.strip()
        self._buf = ""
        if not leftover:
            return []
        return self._accept(leftover)

    def _accept(self, sentence: str) -> list[str]:
        clean = " ".join(sentence.split())
        if not clean:
            return []
        key = _normalize(clean)
        if any(_near(key, seen) for seen in self._seen):
            self.dropped.append(clean)
            return []
        self._seen.append(key)
        self.handed.append(clean)
        return [clean]


def speech_sentences(chunks: list[str]) -> list[str]:
    """The sentences a speech stage would receive. Repeats are already gone."""
    stream = SentenceStream()
    handed: list[str] = []
    for chunk in chunks:
        handed.extend(stream.feed(chunk))
    handed.extend(stream.finish())
    return handed


def _normalize(text: str) -> str:
    kept = [char.lower() if char.isalnum() or char.isspace() else " " for char in text]
    return " ".join("".join(kept).split())


def _near(left: str, right: str) -> bool:
    if left == right:
        return True
    if abs(len(left) - len(right)) > 8:
        return False
    return SequenceMatcher(None, left, right).ratio() >= _NEAR


def _next_sentence(buf: str) -> tuple[str | None, str]:
    for index, char in enumerate(buf):
        if char not in _ENDS:
            continue
        sentence = buf[: index + 1].strip()
        rest = buf[index + 1 :]
        if rest.startswith("\n"):
            rest = rest[1:]
        return sentence, rest
    return None, buf
