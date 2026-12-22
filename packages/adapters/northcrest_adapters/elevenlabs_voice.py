"""ElevenLabs streaming text-to-speech. The API key stays on this object and is never returned."""

import logging
from urllib.parse import quote

import httpx
from northcrest_assistant.errors import VoiceUnavailable, VoiceUpstreamError
from northcrest_assistant.schemas import AudioClip, SynthesisRequest
from northcrest_assistant.voices import DEFAULT_MODEL_ID

log = logging.getLogger(__name__)
_STREAM_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream"
_OUTPUT_FORMAT = "mp3_44100_128"
_TIMEOUT_SECONDS = 30.0
# Soft, steady settings for the default Hailey voice. Latency optimization stays off (0) for quality.
_SMOOTH_VOICE = {
    "stability": 0.55,
    "similarity_boost": 0.8,
    "style": 0.0,
    "use_speaker_boost": True,
}


class ElevenLabsSynthesizer:
    def __init__(self, *, api_key: str, model_id: str, client=None, timeout: float = _TIMEOUT_SECONDS) -> None:
        cleaned = api_key.strip()
        if not cleaned:
            raise VoiceUnavailable()
        self._api_key = cleaned
        self._model_id = model_id.strip() or DEFAULT_MODEL_ID
        self._client = client
        self._timeout = timeout if timeout > 0 else _TIMEOUT_SECONDS

    def __repr__(self) -> str:
        return f"ElevenLabsSynthesizer(model_id={self._model_id!r})"

    @property
    def model_id(self) -> str:
        return self._model_id

    def synthesize(self, request: SynthesisRequest) -> AudioClip:
        try:
            return self._collect(request)
        except VoiceUpstreamError:
            raise
        except Exception:
            raise VoiceUpstreamError("Could not reach ElevenLabs.") from None

    def mpeg(self, voice_id: str, text: str) -> bytes:
        """One mp3 clip. The desk calls synthesize; the phone receptionist calls this."""
        return self.synthesize(SynthesisRequest(text=text, voice_id=voice_id)).content

    def _collect(self, request: SynthesisRequest) -> AudioClip:
        if self._client is not None:
            return self._stream(self._client, request)
        with httpx.Client(timeout=self._timeout) as client:
            return self._stream(client, request)

    def _stream(self, client, request: SynthesisRequest) -> AudioClip:
        opened = client.stream(
            "POST",
            _url(request.voice_id),
            headers=_headers(self._api_key),
            json=_payload(request.text, self._model_id),
            params=_params(),
        )
        with opened as response:
            return _clip(response)


def _url(voice_id: str) -> str:
    return _STREAM_URL.format(voice_id=quote(voice_id, safe=""))


def _headers(api_key: str) -> dict:
    return {"xi-api-key": api_key, "accept": "audio/mpeg", "content-type": "application/json"}


def _payload(text: str, model_id: str) -> dict:
    return {"text": text, "model_id": model_id, "voice_settings": dict(_SMOOTH_VOICE)}


def _params() -> dict:
    return {"output_format": _OUTPUT_FORMAT, "optimize_streaming_latency": "0"}


def _clip(response) -> AudioClip:
    if response.status_code != 200:
        body = response.read()[:300]
        log.warning("ElevenLabs answered %s: %s", response.status_code, body.decode("utf-8", "replace"))
        raise VoiceUpstreamError(_reason(response.status_code))
    content = bytearray()
    for chunk in response.iter_bytes():
        if chunk:
            content.extend(chunk)
    if not content:
        raise VoiceUpstreamError()
    return AudioClip(media_type="audio/mpeg", content=bytes(content))


def _reason(status: int) -> str:
    """A plain sentence for the owner. It says what to check and never repeats what the vendor sent."""
    if status == 401:
        return "ElevenLabs rejected the API key. Check ELEVENLABS_API_KEY on the API service."
    if status in (402, 403):
        return "ElevenLabs will not let this account use this voice. Hailey is a library voice, which needs a paid ElevenLabs plan."
    if status == 404:
        return "ElevenLabs does not know this voice. Check ELEVENLABS_VOICE_ID."
    if status == 429:
        return "ElevenLabs says the account is out of credits or too busy."
    return f"ElevenLabs answered with an error ({status})."
