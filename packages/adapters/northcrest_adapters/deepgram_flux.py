"""Deepgram Flux speech-to-text adapter. Vendor event names stay inside this module."""

from __future__ import annotations

import json
import os
import queue
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from urllib.parse import urlencode

from northcrest_ports.voice_cascade import (
    STT_END_OF_TURN,
    STT_LIKELY_END_OF_TURN,
    STT_PARTIAL,
    STT_SPEECH_STARTED,
    STT_TURN_RESUMED,
    SttEvent,
)

LISTEN_URL = "wss://api.deepgram.com/v2/listen"
MODEL = "flux-general-en"
ENCODING = "mulaw"
SAMPLE_RATE = "8000"
EAGER_EOT_THRESHOLD = "0.6"
CLOSE_STREAM = json.dumps({"type": "CloseStream"})

_EVENT_KIND = {
    "StartOfTurn": STT_SPEECH_STARTED,
    "Update": STT_PARTIAL,
    "EagerEndOfTurn": STT_LIKELY_END_OF_TURN,
    "TurnResumed": STT_TURN_RESUMED,
    "EndOfTurn": STT_END_OF_TURN,
}
_STOP = object()


class DeepgramConfigError(ValueError):
    """DEEPGRAM_API_KEY is missing. Raised only when the adapter is built."""


class SttFailure(RuntimeError):
    """Typed speech-to-text failure the call layer can turn into the fallback message."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


@dataclass
class SttTurnTiming:
    turn_index: int
    speech_started_ms: float | None = None
    first_partial_ms: float | None = None
    likely_end_ms: float | None = None
    end_of_turn_ms: float | None = None
    audio_window_end: float | None = None


@dataclass
class _Clock:
    started: float = field(default_factory=time.perf_counter)

    def ms(self) -> float:
        return (time.perf_counter() - self.started) * 1000


def listen_query() -> str:
    """Query string for every Flux connection. mip_opt_out cannot be omitted."""
    return urlencode(
        {
            "model": MODEL,
            "encoding": ENCODING,
            "sample_rate": SAMPLE_RATE,
            "eager_eot_threshold": EAGER_EOT_THRESHOLD,
            "mip_opt_out": "true",
        }
    )


def listen_url(base: str = LISTEN_URL) -> str:
    return f"{base}?{listen_query()}"


def api_key_from_env() -> str:
    key = os.environ.get("DEEPGRAM_API_KEY", "").strip()
    if not key:
        raise DeepgramConfigError("DEEPGRAM_API_KEY is not set")
    return key


def build_deepgram_stt(**kwargs) -> DeepgramFluxStt:
    return DeepgramFluxStt(api_key_from_env(), **kwargs)


def map_flux_message(raw: str | bytes) -> SttEvent | None:
    payload = _payload(raw)
    if payload is None:
        return None
    if payload.get("type") == "Error":
        raise SttFailure("deepgram_error", str(payload.get("description") or "Deepgram speech-to-text failed"))
    if payload.get("type") != "TurnInfo":
        return None
    kind = _EVENT_KIND.get(str(payload.get("event") or ""))
    if kind is None:
        return None
    window_end = payload.get("audio_window_end")
    stamp = float(window_end) if window_end is not None and kind == STT_END_OF_TURN else None
    return SttEvent(
        kind=kind,
        text=str(payload.get("transcript") or ""),
        turn_index=int(payload.get("turn_index") or 0),
        audio_window_end=stamp,
    )


class DeepgramFluxStt:
    """SttPort over one Flux WebSocket. The key is never logged or returned."""

    def __init__(
        self,
        api_key: str,
        *,
        endpoint: str = LISTEN_URL,
        connect_timeout: float = 3.0,
        read_timeout: float = 4.0,
        max_reconnects: int = 2,
        connector=None,
    ) -> None:
        cleaned = str(api_key or "").strip()
        if not cleaned:
            raise DeepgramConfigError("DEEPGRAM_API_KEY is not set")
        self._api_key = cleaned
        self._endpoint = endpoint
        self._connect_timeout = connect_timeout
        self._read_timeout = read_timeout
        self._max_reconnects = max_reconnects
        self._connector = connector
        self._socket = None
        self._thread: threading.Thread | None = None
        self._events: queue.Queue = queue.Queue()
        self._closed = False
        self._failure: SttFailure | None = None
        self._clock = _Clock()
        self.timings: list[SttTurnTiming] = []
        self.partial_transcript = ""
        self.end_of_turn_timestamp: float | None = None

    def __repr__(self) -> str:
        return "DeepgramFluxStt(model='flux-general-en')"

    def start(self) -> None:
        self._closed = False
        self._failure = None
        self._clock = _Clock()
        self._socket = self._open()
        self._thread = threading.Thread(target=self._read_loop, name="deepgram-flux", daemon=True)
        self._thread.start()

    def feed(self, audio: bytes) -> None:
        self._raise_if_failed()
        if self._socket is None:
            raise SttFailure("not_started", "Deepgram speech-to-text is not started")
        try:
            self._socket.send(audio)
        except Exception as exc:
            raise SttFailure("send_failed", "Deepgram speech-to-text send failed") from exc

    def events(self) -> Iterator[SttEvent]:
        while True:
            item = self._next_event()
            if item is _STOP:
                return
            if isinstance(item, SttFailure):
                raise item
            yield item

    def close(self) -> None:
        self._closed = True
        socket = self._socket
        self._socket = None
        if socket is not None:
            self._close_socket(socket)
        self._events.put(_STOP)
        if self._thread is not None:
            self._thread.join(timeout=self._connect_timeout)
            self._thread = None

    def _open(self):
        url = listen_url(self._endpoint)
        headers = {"Authorization": f"Token {self._api_key}"}
        try:
            if self._connector is not None:
                return self._connector(url, headers, self._connect_timeout)
            from websockets.sync.client import connect

            return connect(
                url,
                additional_headers=headers,
                open_timeout=self._connect_timeout,
                close_timeout=2,
                legacy=True,
            )
        except DeepgramConfigError:
            raise
        except Exception as exc:
            raise SttFailure("connect_timeout", "Deepgram speech-to-text could not connect") from exc

    def _read_loop(self) -> None:
        reconnects = 0
        while not self._closed:
            try:
                raw = self._recv()
            except SttFailure as exc:
                if self._closed:
                    return
                if exc.kind != "disconnected":
                    self._fail(exc)
                    return
                reconnects += 1
                if reconnects > self._max_reconnects or not self._try_reconnect():
                    self._fail(SttFailure("reconnect_exhausted", "Deepgram speech-to-text reconnect failed"))
                    return
                continue
            self._handle(raw)

    def _recv(self):
        socket = self._socket
        if socket is None:
            raise SttFailure("not_started", "Deepgram speech-to-text is not started")
        try:
            return socket.recv(timeout=self._read_timeout)
        except TimeoutError as exc:
            raise SttFailure("read_timeout", "Deepgram speech-to-text timed out") from exc
        except Exception as exc:
            raise SttFailure("disconnected", "Deepgram speech-to-text disconnected") from exc

    def _handle(self, raw) -> None:
        try:
            event = map_flux_message(raw)
        except SttFailure as exc:
            self._fail(exc)
            return
        if event is None:
            return
        self._remember(event)
        self._events.put(event)

    def _remember(self, event: SttEvent) -> None:
        self.partial_transcript = event.text
        timing = self._timing(event.turn_index)
        elapsed = self._clock.ms()
        if event.kind == STT_SPEECH_STARTED and timing.speech_started_ms is None:
            timing.speech_started_ms = elapsed
        if event.kind in {STT_SPEECH_STARTED, STT_PARTIAL} and timing.first_partial_ms is None and event.text:
            timing.first_partial_ms = elapsed
        if event.kind == STT_LIKELY_END_OF_TURN:
            timing.likely_end_ms = elapsed
        if event.kind != STT_END_OF_TURN:
            return
        timing.end_of_turn_ms = elapsed
        timing.audio_window_end = event.audio_window_end
        self.end_of_turn_timestamp = event.audio_window_end

    def _timing(self, turn_index: int) -> SttTurnTiming:
        for row in self.timings:
            if row.turn_index == turn_index:
                return row
        row = SttTurnTiming(turn_index=turn_index)
        self.timings.append(row)
        return row

    def _try_reconnect(self) -> bool:
        try:
            self._socket = self._open()
            return True
        except SttFailure:
            return False

    def _fail(self, failure: SttFailure) -> None:
        self._failure = failure
        self._events.put(failure)

    def _raise_if_failed(self) -> None:
        if self._failure is not None:
            raise self._failure

    def _next_event(self):
        try:
            return self._events.get(timeout=self._read_timeout)
        except queue.Empty as exc:
            if self._closed:
                return _STOP
            failure = SttFailure("read_timeout", "Deepgram speech-to-text timed out")
            self._failure = failure
            raise failure from exc

    def _close_socket(self, socket) -> None:
        try:
            socket.send(CLOSE_STREAM)
        except Exception:
            pass
        try:
            socket.close()
        except Exception:
            pass


def _payload(raw: str | bytes) -> dict | None:
    if isinstance(raw, bytes):
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None
