"""Detect and drop a reply the model spoke twice. The first sentence is left intact."""

from __future__ import annotations


def is_doubled(text: str) -> bool:
    cleaned = " ".join(str(text or "").split())
    if not cleaned:
        return False
    parts = [part.strip() for part in str(text or "").splitlines() if part.strip()]
    if len(parts) >= 2 and parts[0] == parts[1] and all(part == parts[0] for part in parts):
        return True
    half = len(cleaned) // 2
    if len(cleaned) >= 24 and len(cleaned) % 2 == 0 and cleaned[:half] == cleaned[half:]:
        return True
    return False


def collapse_repeat(text: str) -> str:
    raw = str(text or "").strip()
    if not is_doubled(raw):
        return raw
    parts = [part.strip() for part in raw.splitlines() if part.strip()]
    if len(parts) >= 2 and parts[0] == parts[1]:
        return parts[0]
    cleaned = " ".join(raw.split())
    return cleaned[: len(cleaned) // 2].strip()
