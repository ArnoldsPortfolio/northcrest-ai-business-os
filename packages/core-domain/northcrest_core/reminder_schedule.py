"""Which appointment reminders are due. Pure rules: no database, no SMS, no model."""

from datetime import datetime, timedelta

from northcrest_core.send_window import SendWindow, decide


def due_offsets(now: datetime, starts_at: datetime, offsets: tuple[int, ...], already_sent: set[int]) -> list[int]:
    """Offsets whose reminder time has arrived and whose appointment has not started."""
    if now >= starts_at:
        return []
    due: list[int] = []
    for hours in offsets:
        if hours in already_sent:
            continue
        if now >= starts_at - timedelta(hours=hours):
            due.append(hours)
    return due


def hold_until(now: datetime, zone: str, window: SendWindow) -> datetime | None:
    """None when a reminder may send now. Otherwise the next window opening."""
    verdict = decide(now, zone, window)
    if verdict.allowed:
        return None
    return verdict.send_at
