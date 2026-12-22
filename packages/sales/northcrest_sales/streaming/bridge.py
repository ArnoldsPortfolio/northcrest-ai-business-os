"""Bridge one SignalWire media socket to a voice provider. Audio is forwarded as-is."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from functools import partial

import anyio
from starlette.websockets import WebSocketDisconnect

from northcrest_sales.streaming.token import StreamClaims, claims_for_start

logger = logging.getLogger(__name__)


async def serve_media_stream(websocket, provider_factory, prepare, run_tool, finish, redirect) -> None:
    message = await read_start(websocket)
    claims = claims_for_start(message)
    if claims is None:
        await websocket.close(code=1008)
        return
    await _run_claimed(websocket, message, claims, provider_factory, prepare, run_tool, finish, redirect)


async def read_start(websocket, timeout: float = 8) -> dict | None:
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            return None
        message = await _next_message(websocket, remaining)
        if message is None:
            return None
        if message.get("event") == "start":
            return message
        if message.get("event") != "connected":
            return None


async def pump(websocket, provider, claims: StreamClaims, sid: str, run_tool) -> None:
    caller = asyncio.create_task(_from_caller(websocket, provider))
    model = asyncio.create_task(_from_model(websocket, provider, claims, sid, run_tool))
    await _stop_when_either_ends(caller, model)


def stream_sid(message: dict) -> str:
    start = message.get("start") if isinstance(message.get("start"), dict) else {}
    return str(start.get("streamSid") or message.get("streamSid") or "")


async def _run_claimed(websocket, message, claims, provider_factory, prepare, run_tool, finish, redirect) -> None:
    config = await _prepare(prepare, claims)
    if config is None:
        await _fail_open(websocket, claims, redirect, finish)
        return
    provider = provider_factory()
    if not await _connect(provider, config):
        await _fail_open(websocket, claims, redirect, finish)
        return
    started = time.monotonic()
    try:
        await pump(websocket, provider, claims, stream_sid(message), run_tool)
    finally:
        await provider.close()
        await anyio.to_thread.run_sync(partial(finish, claims, max(0, int(time.monotonic() - started))))
        await _close_quietly(websocket)


async def _from_caller(websocket, provider) -> None:
    try:
        await _read_caller(websocket, provider)
    except WebSocketDisconnect:
        return


async def _read_caller(websocket, provider) -> None:
    while True:
        message = _load(await websocket.receive_text())
        if message is None or message.get("event") == "stop":
            return
        if message.get("event") == "media":
            payload = str((message.get("media") or {}).get("payload") or "")
            if payload:
                await provider.send_audio(payload)


async def _from_model(websocket, provider, claims, sid, run_tool) -> None:
    async for event in provider.events():
        await _handle_event(event, websocket, provider, claims, sid, run_tool)


async def _handle_event(event, websocket, provider, claims, sid, run_tool) -> None:
    if event.kind == "audio" and event.audio:
        await websocket.send_json({"event": "media", "streamSid": sid, "media": {"payload": event.audio}})
        return
    if event.kind == "speech_started":
        await websocket.send_json({"event": "clear", "streamSid": sid})
        await provider.cancel_response()
        return
    if event.kind == "tool":
        output = await anyio.to_thread.run_sync(partial(run_tool, claims, event.name, dict(event.arguments)))
        await provider.submit_tool_result(event.call_id, output)


async def _stop_when_either_ends(caller, model) -> None:
    _done, pending = await asyncio.wait({caller, model}, return_when=asyncio.FIRST_COMPLETED)
    for task in pending:
        task.cancel()
    results = await asyncio.gather(caller, model, return_exceptions=True)
    for result in results:
        if isinstance(result, Exception):
            logger.warning("voice stream ended: %s", type(result).__name__)


async def _prepare(prepare, claims):
    try:
        return await anyio.to_thread.run_sync(partial(prepare, claims))
    except Exception:  # noqa: BLE001 — a bad setup returns the call to the script
        logger.exception("could not prepare the receptionist")
        return None


async def _connect(provider, config) -> bool:
    try:
        await provider.connect(config)
    except Exception:  # noqa: BLE001 — a dead upstream returns the call to the script
        logger.exception("realtime voice connect failed")
        await provider.close()
        return False
    return True


async def _fail_open(websocket, claims: StreamClaims, redirect, finish) -> None:
    try:
        await anyio.to_thread.run_sync(partial(redirect, claims.call_sid))
    except Exception:  # noqa: BLE001 — the socket still closes if the fallback update fails
        logger.exception("could not return the call to the scripted receptionist")
    await websocket.close(code=1011)
    await anyio.to_thread.run_sync(partial(finish, claims, 0))


async def _close_quietly(websocket) -> None:
    try:
        await websocket.close(code=1000)
    except RuntimeError:
        return


async def _next_message(websocket, timeout: float) -> dict | None:
    try:
        raw = await asyncio.wait_for(websocket.receive_text(), timeout)
    except (TimeoutError, WebSocketDisconnect):
        return None
    return _load(raw)


def _load(raw: object) -> dict | None:
    try:
        data = json.loads(str(raw))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None
