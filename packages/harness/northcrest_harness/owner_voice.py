"""Owner voice chat. Meter first, then the speech ports. A missing key does not play a mock."""

import logging

from northcrest_harness.speech import speech_ports
from northcrest_harness.voice_meter import VoiceMeter

logger = logging.getLogger("northcrest.assistant")
_ROLES = frozenset({"owner", "admin", "dispatcher", "technician", "platform_admin"})
_GREETING = "I'm here. What do you need?"
VOICE_UNAVAILABLE = "Voice isn't available right now — you can type instead."


def start_owner_voice(
    role: str,
    tier: str,
    used_minutes: int,
    audio: bytes,
    api_key: str = "",
    allow_mock: bool = False,
) -> dict:
    if role not in _ROLES:
        return _stopped("idle", "The Personal Assistant Agent is not available for this role", mocked=False)
    meter = VoiceMeter().allow(tier, used_minutes)
    if not meter["allowed"]:
        return _stopped("capped", meter["message"], mocked=False)
    if not str(api_key).strip():
        if not allow_mock:
            logger.warning("ELEVENLABS_API_KEY is not set")
            return _stopped("idle", VOICE_UNAVAILABLE, mocked=False)
    stt, tts = speech_ports(api_key)
    heard = stt.transcribe(audio)
    spoken = tts.speak(_GREETING)
    line = spoken.audio.decode() if spoken.mocked else _GREETING
    return {
        "allowed": True,
        "phase": "speaking",
        "message": "",
        "mocked": heard.mocked and spoken.mocked,
        "transcript": [{"role": "owner", "text": heard.text}, {"role": "assistant", "text": line}],
    }


def _stopped(phase: str, message: str, *, mocked: bool) -> dict:
    return {"allowed": phase != "idle", "phase": phase, "message": message, "mocked": mocked, "transcript": []}
