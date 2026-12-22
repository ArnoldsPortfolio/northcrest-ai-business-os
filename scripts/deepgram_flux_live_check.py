"""Opt-in live Deepgram Flux check. Does not run in CI.

Requires DEEPGRAM_LIVE_CHECK=1 and DEEPGRAM_API_KEY. Streams an 8 kHz mu-law WAV
at real-time pace and prints domain events, the transcript, and timings.
"""

from __future__ import annotations

import os
import sys
import time
import wave
from pathlib import Path

from northcrest_adapters.deepgram_flux import DeepgramConfigError, SttFailure, build_deepgram_stt

FRAME_MS = 80
SAMPLE_RATE = 8000
FRAME_BYTES = SAMPLE_RATE * FRAME_MS // 1000


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if os.environ.get("DEEPGRAM_LIVE_CHECK", "").strip() != "1":
        raise SystemExit("Set DEEPGRAM_LIVE_CHECK=1 to run the live Deepgram check.")
    if len(args) != 1:
        raise SystemExit("Usage: DEEPGRAM_LIVE_CHECK=1 python3 scripts/deepgram_flux_live_check.py clip.wav")
    audio = _mulaw_frames(Path(args[0]))
    try:
        stt = build_deepgram_stt()
    except DeepgramConfigError as exc:
        raise SystemExit(str(exc)) from exc
    stt.start()
    try:
        _stream(stt, audio)
        _drain(stt)
    except SttFailure as exc:
        raise SystemExit(f"{exc.kind}: {exc}") from exc
    finally:
        stt.close()
    return 0


def _stream(stt, frames: list[bytes]) -> None:
    for frame in frames:
        stt.feed(frame)
        time.sleep(FRAME_MS / 1000)


def _drain(stt) -> None:
    deadline = time.perf_counter() + 6
    for event in stt.events():
        print(f"{event.kind}\tturn={event.turn_index}\t{event.text}")
        if event.kind == "end_of_turn":
            print(f"end_of_turn_timestamp\t{event.audio_window_end}")
            break
        if time.perf_counter() > deadline:
            break
    for row in stt.timings:
        print(
            "timing"
            f"\tturn={row.turn_index}"
            f"\tspeech_started_ms={row.speech_started_ms}"
            f"\tfirst_partial_ms={row.first_partial_ms}"
            f"\tlikely_end_ms={row.likely_end_ms}"
            f"\tend_of_turn_ms={row.end_of_turn_ms}"
            f"\taudio_window_end={row.audio_window_end}"
        )
    print(f"transcript\t{stt.partial_transcript}")


def _mulaw_frames(path: Path) -> list[bytes]:
    with wave.open(str(path), "rb") as handle:
        if handle.getnchannels() != 1 or handle.getframerate() != SAMPLE_RATE or handle.getsampwidth() != 1:
            raise SystemExit("WAV must be 8 kHz mono mu-law")
        if handle.getcomptype() not in {"NONE", "ULAW"}:
            raise SystemExit("WAV must be 8 kHz mono mu-law")
        raw = handle.readframes(handle.getnframes())
    return [raw[index : index + FRAME_BYTES] for index in range(0, len(raw), FRAME_BYTES) if raw[index : index + FRAME_BYTES]]


if __name__ == "__main__":
    raise SystemExit(main())
