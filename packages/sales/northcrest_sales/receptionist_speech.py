"""Spoken lines for the phone receptionist.

ElevenLabs audio when a clip is ready. SignalWire's Say voice when it is not.
This module does not call the Personal Assistant and does not open a socket.
"""

import base64
import hashlib
import hmac
import json
import logging
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol
from xml.sax.saxutils import escape

log = logging.getLogger("northcrest.voice")

FALLBACK_VOICE = "Polly.Joanna"
AUDIO_PATH = "/v1/webhooks/signalwire/voice/audio"
MAX_SPOKEN = 600
PLAY_TTL_SECONDS = 600
CACHE_ITEMS = 128
CACHE_TTL_SECONDS = 60 * 60
_SKEW_SECONDS = 30
_TOKEN_LIMIT = 4096
_VOICE_ID = re.compile(r"^[A-Za-z0-9]{10,40}$")


def say_markup(text: str) -> str:
    return f'<Say voice="{FALLBACK_VOICE}">{escape(text)}</Say>'


class ClipSource(Protocol):
    def clip(self, voice_id: str, text: str) -> bytes: ...


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class SpeechCache:
    """Process-local LRU. The key is the voice id and a hash of the exact text."""

    def __init__(self, max_items: int = CACHE_ITEMS, ttl_seconds: int = CACHE_TTL_SECONDS, clock: Callable[[], float] | None = None) -> None:
        self._max = max_items
        self._ttl = ttl_seconds
        self._clock = clock or time.time
        self._items: OrderedDict[tuple[str, str], tuple[float, bytes]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, voice_id: str, text: str) -> bytes | None:
        key = (voice_id, text_hash(text))
        with self._lock:
            return self._fresh(key)

    def put(self, voice_id: str, text: str, audio: bytes) -> None:
        if not audio:
            return
        key = (voice_id, text_hash(text))
        with self._lock:
            self._items[key] = (self._clock() + self._ttl, audio)
            self._items.move_to_end(key)
            while len(self._items) > self._max:
                self._items.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def _fresh(self, key: tuple[str, str]) -> bytes | None:
        found = self._items.get(key)
        if found is None:
            return None
        expires, audio = found
        if expires <= self._clock():
            self._items.pop(key, None)
            return None
        self._items.move_to_end(key)
        return audio


@dataclass(frozen=True)
class PlayTicket:
    voice_id: str
    text: str
    status: str


@dataclass(frozen=True)
class SpokenAudio:
    status: int
    body: bytes
    media_type: str


def _blank(status: str) -> PlayTicket:
    return PlayTicket("", "", status)


class PlaySigner:
    """HMAC-SHA256 over voice, text, and expiry. The signing key is the SignalWire key."""

    def __init__(self, signing_key: str, base_url: str, ttl_seconds: int = PLAY_TTL_SECONDS, clock: Callable[[], float] | None = None) -> None:
        self._key = signing_key.strip()
        self._base = base_url.strip().rstrip("/")
        self._ttl = ttl_seconds
        self._clock = clock or time.time

    @property
    def configured(self) -> bool:
        return bool(self._key) and (self._base.startswith("https://") or self._base.startswith("http://"))

    def url(self, voice_id: str, text: str) -> str:
        return f"{self._base}{AUDIO_PATH}/{self.issue(voice_id, text)}"

    def issue(self, voice_id: str, text: str) -> str:
        payload = _payload(voice_id, text, int(self._clock()) + self._ttl)
        return f"{payload}.{_mac(self._key, payload)}"

    def read(self, token: str) -> PlayTicket:
        payload, signature = _parts(token, self._key)
        if payload is None or not hmac.compare_digest(_mac(self._key, payload), signature):
            return _blank("invalid")
        data = _decode(payload)
        if data is None:
            return _blank("invalid")
        return self._accept(data)

    def _accept(self, data: dict) -> PlayTicket:
        voice_id, text, exp = data.get("v"), data.get("t"), data.get("e")
        if not _fields(voice_id, text, exp):
            return _blank("invalid")
        return self._window(str(voice_id), str(text), int(exp))

    def _window(self, voice_id: str, text: str, exp: int) -> PlayTicket:
        now = int(self._clock())
        if exp <= now:
            return _blank("expired")
        if exp > now + self._ttl + _SKEW_SECONDS:
            return _blank("invalid")
        return PlayTicket(voice_id, text, "valid")


def _fields(voice_id: object, text: object, exp: object) -> bool:
    if not isinstance(voice_id, str) or not isinstance(text, str):
        return False
    if isinstance(exp, bool) or not isinstance(exp, int):
        return False
    if _VOICE_ID.fullmatch(voice_id) is None:
        return False
    return 0 < len(text) <= MAX_SPOKEN


def _parts(token: str, key: str) -> tuple[str | None, str]:
    if not key or not token or len(token) > _TOKEN_LIMIT or token.count(".") != 1:
        return None, ""
    payload, signature = token.split(".", 1)
    if not payload or not signature:
        return None, ""
    return payload, signature


def _payload(voice_id: str, text: str, exp: int) -> str:
    body = json.dumps({"v": voice_id, "t": text, "e": exp}, separators=(",", ":"), ensure_ascii=False)
    return base64.urlsafe_b64encode(body.encode()).decode().rstrip("=")


def _decode(payload: str) -> dict | None:
    try:
        padded = payload + "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode()))
    except (ValueError, json.JSONDecodeError, UnicodeError):
        return None
    return data if isinstance(data, dict) else None


def _mac(key: str, payload: str) -> str:
    return hmac.new(key.encode(), payload.encode(), hashlib.sha256).hexdigest()


class ReceptionistSpeech:
    """Chooses Play or Say for one receptionist line and serves the signed clip."""

    def __init__(
        self,
        *,
        voice_id: str,
        base_url: str,
        signing_key: str,
        clips: ClipSource | None,
        cache: SpeechCache,
        clock: Callable[[], float] | None = None,
        ttl_seconds: int = PLAY_TTL_SECONDS,
    ) -> None:
        self._voice_id = voice_id.strip()
        self._clips = clips
        self._cache = cache
        self._signer = PlaySigner(signing_key, base_url, ttl_seconds, clock)

    def markup(self, text: str) -> str:
        spoken = " ".join(str(text or "").split())
        played = self._play(spoken)
        return played if played else say_markup(spoken)

    def audio(self, token: str) -> SpokenAudio:
        ticket = self._signer.read(token)
        if ticket.status != "valid":
            reason = "expired" if ticket.status == "expired" else "invalid"
            return SpokenAudio(403, reason.encode(), "text/plain")
        cached = self._cache.get(ticket.voice_id, ticket.text)
        if cached is not None:
            return SpokenAudio(200, cached, "audio/mpeg")
        fresh = self._load(ticket.voice_id, ticket.text)
        if fresh is None:
            return SpokenAudio(503, b"", "text/plain")
        self._cache.put(ticket.voice_id, ticket.text, fresh)
        return SpokenAudio(200, fresh, "audio/mpeg")

    def _play(self, text: str) -> str | None:
        if not self._ready(text) or not self._remember(text):
            return None
        return f"<Play>{escape(self._signer.url(self._voice_id, text))}</Play>"

    def _ready(self, text: str) -> bool:
        if not text or len(text) > MAX_SPOKEN or self._clips is None or not self._signer.configured:
            return False
        return _VOICE_ID.fullmatch(self._voice_id) is not None

    def _remember(self, text: str) -> bool:
        if self._cache.get(self._voice_id, text) is not None:
            return True
        audio = self._load(self._voice_id, text)
        if audio is None:
            return False
        self._cache.put(self._voice_id, text, audio)
        return True

    def _load(self, voice_id: str, text: str) -> bytes | None:
        if self._clips is None:
            return None
        try:
            audio = self._clips.clip(voice_id, text)
        except Exception as exc:
            # A vendor failure has to become Say. The call must not drop.
            log.warning("phone receptionist could not use ElevenLabs (%s)", type(exc).__name__)
            return None
        return audio or None
