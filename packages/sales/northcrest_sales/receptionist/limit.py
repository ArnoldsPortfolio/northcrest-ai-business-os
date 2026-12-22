"""Optional request pacing for the benchmark. A phone call does not use this."""

from __future__ import annotations

import time


class RateLimitedLlm:
    def __init__(self, inner, rpm: int) -> None:
        self._inner = inner
        self._gap = 60.0 / rpm if rpm > 0 else 0.0
        self._last = 0.0

    def pace(self) -> None:
        if not self._gap:
            return
        wait = self._gap - (time.perf_counter() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.perf_counter()

    def stream_turn(self, request):
        yield from self._inner.stream_turn(request)
