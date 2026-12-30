"""The four W1 KPIs, worked out from the events the workflow emits. Pure: give it a list of event dicts, get numbers back (None when there is no data).

- answer_rate: answered calls / all calls
- missed_call_recovery_rate: missed calls later marked recovered / missed calls (`missed_call_recovered` is emitted when a callback connects)
- avg_first_response_seconds: mean of the `first_response` events
- lead_to_booked_rate: leads later marked booked / distinct leads (`lead_booked` comes from the booking workflow)
"""


def _ratio(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def summarize(events: list[dict]) -> dict:
    count = lambda name: sum(1 for e in events if e.get("name") == name)  # noqa: E731
    answered, missed = count("call_answered"), count("call_missed")
    seconds = [float(e["seconds"]) for e in events if e.get("name") == "first_response" and "seconds" in e]
    leads = {e.get("lead_id") for e in events if e.get("name") == "lead_source"}
    booked = {e.get("lead_id") for e in events if e.get("name") == "lead_booked"} & leads
    return {
        "answer_rate": _ratio(answered, answered + missed),
        "missed_call_recovery_rate": _ratio(count("missed_call_recovered"), missed),
        "avg_first_response_seconds": round(sum(seconds) / len(seconds), 1) if seconds else None,
        "lead_to_booked_rate": _ratio(len(booked), len(leads)),
    }
