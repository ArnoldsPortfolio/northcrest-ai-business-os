"""OpenAI Realtime audio for one call. 8 kHz G.711 μ-law in and out, so the phone audio is not resampled."""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator
from urllib.parse import quote

from northcrest_sales.streaming.catalog import tool_specs
from northcrest_sales.streaming.port import StreamConfig, VoiceEvent
from northcrest_sales.streaming.token import StreamSetupError

REALTIME_URL = "wss://api.openai.com/v1/realtime"
DEFAULT_MODEL = "gpt-realtime-2.1"
DEFAULT_VOICE = "shimmer"
# OpenAI's current name for 8 kHz G.711 μ-law. The older session field called this g711_ulaw.
PCMU = {"type": "audio/pcmu"}
VOICES = {"alloy", "ash", "ballad", "coral", "echo", "sage", "shimmer", "verse", "marin", "cedar"}
_AUDIO_DELTAS = {"response.output_audio.delta", "response.audio.delta"}


def session_update(config: StreamConfig, voice: str) -> dict:
    return {
        "type": "session.update",
        "session": {
            "type": "realtime",
            "instructions": config.instructions,
            "tool_choice": "auto",
            "tools": tool_specs(),
            "audio": {
                "input": {
                    "format": PCMU,
                    "turn_detection": {
                        "type": "server_vad",
                        "threshold": 0.5,
                        "prefix_padding_ms": 200,
                        "silence_duration_ms": 400,
                        "create_response": True,
                        "interrupt_response": True,
                    },
                },
                "output": {"format": PCMU, "voice": voice},
            },
        },
    }


def event_from_payload(payload: dict) -> VoiceEvent | None:
    kind = str(payload.get("type") or "")
    if kind in _AUDIO_DELTAS:
        delta = str(payload.get("delta") or "")
        return VoiceEvent.audio_out(delta) if delta else None
    if kind == "input_audio_buffer.speech_started":
        return VoiceEvent.speech_started()
    if kind == "response.function_call_arguments.done":
        return _tool_event(payload)
    return None


class OpenAIRealtimeVoiceProvider:
    def __init__(self, api_key: str | None = None, connect=None, voice: str | None = None, model: str | None = None) -> None:
        self._key = (os.environ.get("OPENAI_API_KEY", "") if api_key is None else api_key).strip()
        self._connect = connect or open_realtime_socket
        self._voice = _voice(voice)
        self._model = _model(model)
        self._ws = None

    async def connect(self, config: StreamConfig) -> None:
        if not self._key:
            raise StreamSetupError("OPENAI_API_KEY is not set")
        url = f"{REALTIME_URL}?model={quote(self._model)}"
        self._ws = await self._connect(url, {"Authorization": f"Bearer {self._key}"})
        try:
            await self._ws.send(json.dumps(session_update(config, self._voice)))
            await self._ws.send(json.dumps({"type": "response.create"}))
        except Exception:  # noqa: BLE001 — close the socket, then let the bridge fall back
            await self.close()
            raise

    async def send_audio(self, payload_b64: str) -> None:
        await self._send({"type": "input_audio_buffer.append", "audio": payload_b64})

    async def cancel_response(self) -> None:
        await self._send({"type": "response.cancel"})

    async def submit_tool_result(self, call_id: str, output: str) -> None:
        item = {"type": "function_call_output", "call_id": call_id, "output": output}
        await self._send({"type": "conversation.item.create", "item": item})
        await self._send({"type": "response.create"})

    async def events(self) -> AsyncIterator[VoiceEvent]:
        if self._ws is None:
            return
        async for raw in self._ws:
            event = event_from_payload(_json(raw))
            if event is not None:
                yield event

    async def close(self) -> None:
        socket, self._ws = self._ws, None
        if socket is not None:
            await socket.close()

    async def _send(self, payload: dict) -> None:
        if self._ws is None:
            raise StreamSetupError("The realtime session is not open")
        await self._ws.send(json.dumps(payload))


async def open_realtime_socket(url: str, headers: dict):
    import websockets

    return await websockets.connect(url, additional_headers=headers, open_timeout=5, max_size=4_000_000, proxy=None)


def _tool_event(payload: dict) -> VoiceEvent | None:
    name = str(payload.get("name") or "")
    call_id = str(payload.get("call_id") or "")
    if not name or not call_id:
        return None
    return VoiceEvent.tool(name, _arguments(payload.get("arguments")), call_id)


def _arguments(raw: object) -> dict:
    if isinstance(raw, dict):
        return raw
    try:
        data = json.loads(str(raw or "{}"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _json(raw: object) -> dict:
    if isinstance(raw, bytes):
        raw = raw.decode()
    try:
        data = json.loads(str(raw))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _voice(value: str | None) -> str:
    picked = (value if value is not None else os.environ.get("VOICE_REALTIME_VOICE", "")).strip().lower()
    return picked if picked in VOICES else DEFAULT_VOICE


def _model(value: str | None) -> str:
    picked = (value if value is not None else os.environ.get("VOICE_REALTIME_MODEL", "")).strip()
    if picked and all(ch.isalnum() or ch in "._-" for ch in picked) and len(picked) <= 64:
        return picked
    return DEFAULT_MODEL
