"""Record API 500s. Logging never changes the response the caller already earned."""

import time

from fastapi import Request
from northcrest_observability.recorder import ObservabilityRecorder


class ObservabilityCapture:
    async def handle(self, request: Request, call_next):
        started = time.monotonic()
        try:
            response = await call_next(request)
        except Exception as exc:
            self._crash(request, exc, started)
            raise
        if response.status_code >= 500:
            self._status(request, response.status_code, started)
        return response

    def _crash(self, request: Request, exc: Exception, started: float) -> None:
        self._record(request.url.path, type(exc).__name__, 500, started)

    def _status(self, request: Request, status_code: int, started: float) -> None:
        self._record(request.url.path, f"HTTP {status_code}", status_code, started)

    def _record(self, path: str, message: str, status_code: int, started: float) -> None:
        if path == "/health":
            return
        duration_ms = int((time.monotonic() - started) * 1000)
        ObservabilityRecorder(_dsn()).api_error(path, message, status_code, duration_ms)


def _dsn() -> str:
    from northcrest_api.main import settings

    return settings().database_url
