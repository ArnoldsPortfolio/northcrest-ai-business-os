"""Deepgram Flux STT adapter against a fake WebSocket server. No live key."""

from __future__ import annotations

import json
import threading
import time
from urllib.parse import parse_qs, urlparse

import pytest
from northcrest_adapters.deepgram_flux import (
    DeepgramConfigError,
    DeepgramFluxStt,
    SttFailure,
    build_deepgram_stt,
    listen_query,
    listen_url,
    map_flux_message,
)
from northcrest_ports.voice_cascade import (
    STT_END_OF_TURN,
    STT_LIKELY_END_OF_TURN,
    STT_PARTIAL,
    STT_SPEECH_STARTED,
    STT_TURN_RESUMED,
)
from websockets.sync.server import serve

KEY = "dg-test-key-not-real"


class FakeFluxServer:
    def __init__(self, script: list[dict] | None = None, *, hang: bool = False, drop_once: bool = False) -> None:
        self.script = list(script or [])
        self.hang = hang
        self.drop_once = drop_once
        self.paths: list[str] = []
        self.headers: list[str] = []
        self.audio_bytes = 0
        self.closed_stream = False
        self._server = None
        self._thread: threading.Thread | None = None
        self.url = ""

    def start(self) -> str:
        self._server = serve(self._handler, "127.0.0.1", 0)
        port = self._server.socket.getsockname()[1]
        self.url = f"ws://127.0.0.1:{port}/v2/listen"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self.url

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server = None

    def _handler(self, websocket) -> None:
        request = websocket.request
        self.paths.append(request.path)
        self.headers.append(str(request.headers.get("Authorization") or ""))
        websocket.send(json.dumps({"type": "Connected", "request_id": "req-1", "sequence_id": 0}))
        if self.hang:
            time.sleep(2)
            return
        if self.drop_once:
            self.drop_once = False
            websocket.close()
            return
        for message in websocket:
            if isinstance(message, bytes):
                self.audio_bytes += len(message)
                self._emit(websocket)
                continue
            payload = json.loads(message)
            if payload.get("type") == "CloseStream":
                self.closed_stream = True
                return

    def _emit(self, websocket) -> None:
        if not self.script:
            return
        websocket.send(json.dumps(self.script.pop(0)))


def _turn(event: str, transcript: str, *, turn_index: int = 0, window_end: float = 1.2) -> dict:
    row = {
        "type": "TurnInfo",
        "request_id": "req-1",
        "sequence_id": 1,
        "event": event,
        "turn_index": turn_index,
        "audio_window_start": 0.0,
        "audio_window_end": window_end,
        "transcript": transcript,
        "words": [],
        "end_of_turn_confidence": 0.8,
    }
    if event == "EndOfTurn":
        row["trigger"] = "model"
    return row


def test_listen_url_always_opts_out_of_model_improvement() -> None:
    query = parse_qs(listen_query())
    assert query["mip_opt_out"] == ["true"]
    assert query["model"] == ["flux-general-en"]
    assert query["encoding"] == ["mulaw"]
    assert query["sample_rate"] == ["8000"]
    assert "mip_opt_out=true" in listen_url()
    assert listen_url.__code__.co_argcount == 1


def test_missing_key_is_a_typed_config_error(monkeypatch) -> None:
    monkeypatch.delenv("DEEPGRAM_API_KEY", raising=False)
    with pytest.raises(DeepgramConfigError, match="DEEPGRAM_API_KEY"):
        build_deepgram_stt()
    with pytest.raises(DeepgramConfigError):
        DeepgramFluxStt("")


def test_api_startup_does_not_need_the_deepgram_key(monkeypatch) -> None:
    monkeypatch.delenv("DEEPGRAM_API_KEY", raising=False)
    from northcrest_api.main import app

    assert app.title


def test_repr_and_query_do_not_carry_the_key() -> None:
    adapter = DeepgramFluxStt(KEY)
    assert KEY not in repr(adapter)
    assert KEY not in listen_url()


def test_flux_events_map_to_domain_events() -> None:
    assert map_flux_message(json.dumps(_turn("StartOfTurn", "Hi"))).kind == STT_SPEECH_STARTED
    assert map_flux_message(json.dumps(_turn("Update", "Hi I"))).kind == STT_PARTIAL
    assert map_flux_message(json.dumps(_turn("EagerEndOfTurn", "Hi I need help"))).kind == STT_LIKELY_END_OF_TURN
    assert map_flux_message(json.dumps(_turn("TurnResumed", "Hi I need help today"))).kind == STT_TURN_RESUMED
    ended = map_flux_message(json.dumps(_turn("EndOfTurn", "Hi I need help today.", window_end=1.7)))
    assert ended.kind == STT_END_OF_TURN
    assert ended.audio_window_end == 1.7
    assert ended.text == "Hi I need help today."


def test_fake_server_streams_partials_and_records_timings() -> None:
    server = FakeFluxServer(
        [
            _turn("StartOfTurn", "The AC"),
            _turn("Update", "The AC is"),
            _turn("EagerEndOfTurn", "The AC is out"),
            _turn("TurnResumed", "The AC is out today"),
            _turn("EndOfTurn", "The AC is out today.", window_end=1.9),
        ]
    )
    endpoint = server.start()
    adapter = DeepgramFluxStt(KEY, endpoint=endpoint, read_timeout=2.0)
    try:
        adapter.start()
        seen = []
        stream = adapter.events()
        for _ in range(5):
            adapter.feed(b"\xff" * 160)
            seen.append(next(stream))
        assert [event.kind for event in seen] == [
            STT_SPEECH_STARTED,
            STT_PARTIAL,
            STT_LIKELY_END_OF_TURN,
            STT_TURN_RESUMED,
            STT_END_OF_TURN,
        ]
        assert adapter.partial_transcript == "The AC is out today."
        assert adapter.end_of_turn_timestamp == 1.9
        assert adapter.timings[0].end_of_turn_ms is not None
        query = parse_qs(urlparse(server.paths[0]).query)
        assert query["mip_opt_out"] == ["true"]
        assert server.headers[0] == f"Token {KEY}"
        adapter.close()
        assert server.closed_stream is True
        assert server.audio_bytes == 800
    finally:
        adapter.close()
        server.stop()


def test_read_timeout_is_a_typed_failure() -> None:
    server = FakeFluxServer(hang=True)
    endpoint = server.start()
    adapter = DeepgramFluxStt(KEY, endpoint=endpoint, read_timeout=0.2, max_reconnects=0)
    try:
        adapter.start()
        with pytest.raises(SttFailure, match="timed out") as caught:
            next(adapter.events())
        assert caught.value.kind == "read_timeout"
    finally:
        adapter.close()
        server.stop()


def test_reconnect_is_bounded() -> None:
    server = FakeFluxServer(drop_once=True)
    endpoint = server.start()
    adapter = DeepgramFluxStt(KEY, endpoint=endpoint, read_timeout=1.0, max_reconnects=1)
    try:
        adapter.start()
        deadline = time.time() + 2
        while len(server.paths) < 2 and time.time() < deadline:
            time.sleep(0.05)
        assert len(server.paths) >= 2
        adapter.feed(b"\xff" * 80)
        query = parse_qs(urlparse(server.paths[-1]).query)
        assert query["mip_opt_out"] == ["true"]
    finally:
        adapter.close()
        server.stop()


def test_reconnect_stops_after_the_bound() -> None:
    server = FakeFluxServer(drop_once=True)
    endpoint = server.start()
    adapter = DeepgramFluxStt(KEY, endpoint=endpoint, read_timeout=0.4, max_reconnects=0)
    try:
        adapter.start()
        with pytest.raises(SttFailure) as caught:
            next(adapter.events())
        assert caught.value.kind == "reconnect_exhausted"
    finally:
        adapter.close()
        server.stop()


def test_live_check_does_not_run_without_the_opt_in(monkeypatch) -> None:
    monkeypatch.delenv("DEEPGRAM_LIVE_CHECK", raising=False)
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "scripts" / "deepgram_flux_live_check.py"
    spec = importlib.util.spec_from_file_location("deepgram_flux_live_check", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    with pytest.raises(SystemExit, match="DEEPGRAM_LIVE_CHECK"):
        module.main(["clip.wav"])


def test_fatal_error_is_a_typed_failure() -> None:
    with pytest.raises(SttFailure) as caught:
        map_flux_message(json.dumps({"type": "Error", "code": "INTERNAL_SERVER_ERROR", "description": "upstream failed"}))
    assert caught.value.kind == "deepgram_error"
