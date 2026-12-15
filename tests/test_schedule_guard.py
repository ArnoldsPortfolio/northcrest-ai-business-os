"""Schedule warnings become proposals. Only a click applies a fix."""

from northcrest_harness.schedule_guard import GuardSettings, apply_fix, propose, scan

_JOBS = [
    {"id": "a", "technician_id": "tech-1", "start": 480, "end": 540},
    {"id": "b", "technician_id": "tech-1", "start": 550, "end": 600},
]
_MEETING = [{"id": "m1", "start": 500, "end": 530}]


def test_flags_a_short_gap_overload_and_a_meeting_on_a_job() -> None:
    crowded = [{"id": str(index), "technician_id": "tech-1", "start": index, "end": index + 1} for index in range(7)]
    warnings = scan(_JOBS, _MEETING, GuardSettings())
    kinds = {item["kind"] for item in warnings}
    assert "drive_gap" in kinds
    assert "meeting_on_job" in kinds
    overload = scan(crowded, [], GuardSettings(max_jobs=6))
    assert overload[0]["kind"] == "overload"


def test_chat_and_voice_share_a_plan_and_a_click_applies_it() -> None:
    warnings = scan(_JOBS, [], GuardSettings())
    chat = propose(warnings, channel="chat")
    voice = propose(warnings, channel="voice")
    assert chat[0]["plan"] == voice[0]["plan"]
    assert apply_fix(chat[0], clicked=False)["applied"] is False
    applied = apply_fix(voice[0], clicked=True)
    assert applied["applied"] is True
    assert applied["appointment_id"] == "b"
