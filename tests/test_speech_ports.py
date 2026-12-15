"""ElevenLabs is selected only when a key is present. Otherwise speech is mocked."""

from northcrest_harness.speech import ElevenLabsStt, ElevenLabsTts, MockStt, MockTts, VoiceSession, speech_ports


def test_no_key_hears_and_speaks_without_a_network_call() -> None:
    stt, tts = speech_ports("")
    assert isinstance(stt, MockStt)
    assert isinstance(tts, MockTts)
    session = VoiceSession(stt, tts)
    assert session.hear(b"audio") == "mock transcript"
    spoken = session.speak("We are open at 8.")
    assert spoken.mocked is True
    assert spoken.audio == b"We are open at 8."


def test_a_key_selects_elevenlabs_for_both_directions() -> None:
    stt, tts = speech_ports("test-key")
    assert isinstance(stt, ElevenLabsStt)
    assert isinstance(tts, ElevenLabsTts)
