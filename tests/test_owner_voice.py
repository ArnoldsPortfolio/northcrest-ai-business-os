"""Owner voice uses the speech ports and stops at the tier cap."""

from northcrest_harness.owner_voice import start_owner_voice


def test_a_missing_key_does_not_play_the_mock() -> None:
    result = start_owner_voice("owner", "starter", 0, b"clip", "")
    assert result["phase"] == "idle"
    assert result["mocked"] is False
    assert result["transcript"] == []
    assert "type instead" in result["message"]


def test_owner_hears_the_mock_only_when_a_test_allows_it() -> None:
    result = start_owner_voice("owner", "starter", 0, b"clip", "", allow_mock=True)
    assert result["phase"] == "speaking"
    assert result["mocked"] is True
    assert result["transcript"][0]["text"] == "mock transcript"
    assert result["transcript"][1]["role"] == "assistant"


def test_a_guest_cannot_start_voice_chat() -> None:
    result = start_owner_voice("guest", "starter", 0, b"clip", "")
    assert result["phase"] == "idle"
    assert result["transcript"] == []
    assert "not available" in result["message"]


def test_a_technician_reaches_the_same_missing_key_path() -> None:
    result = start_owner_voice("technician", "starter", 0, b"clip", "")
    assert "type instead" in result["message"]


def test_the_cap_stops_the_call_before_speech() -> None:
    result = start_owner_voice("dispatcher", "starter", 100, b"clip", "")
    assert result["phase"] == "capped"
    assert "paused" in result["message"].lower()
    assert result["transcript"] == []
