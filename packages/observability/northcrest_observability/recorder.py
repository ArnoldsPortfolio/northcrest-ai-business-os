"""Write one structured event. A store failure never raises into the request or the worker."""

import logging

from northcrest_db.observability_store import ObservabilityStore

from northcrest_observability.redact import LogRedactor
from northcrest_observability.retention import RetentionWindow

logger = logging.getLogger("northcrest.observability")


class ObservabilityRecorder:
    def __init__(self, dsn: str, store: ObservabilityStore | None = None, redactor: LogRedactor | None = None) -> None:
        self._store = store or ObservabilityStore(dsn)
        self._redactor = redactor or LogRedactor()
        self._retention = RetentionWindow()

    def api_error(self, source: str, message: str, status_code: int, duration_ms: int | None = None) -> None:
        self._write(
            {
                "category": "api",
                "level": "error",
                "service": "api",
                "source": source,
                "message": self._redactor.clean(message),
                "status_code": status_code,
                "duration_ms": duration_ms,
                "status": "failed",
            }
        )

    def run(self, category: str, source: str, status: str, duration_ms: int, summary: dict, message: str = "") -> None:
        level = "error" if status == "failed" else "info"
        self._write(
            {
                "category": category,
                "level": level,
                "service": "worker",
                "source": source,
                "message": self._redactor.clean(message or source),
                "duration_ms": duration_ms,
                "status": status,
                "summary": _safe_summary(summary),
            }
        )

    def prune(self) -> int:
        try:
            return self._store.prune(self._retention.days())
        except Exception:
            logger.exception("observability prune failed")
            return 0

    def _write(self, event: dict) -> None:
        try:
            self._store.insert(event)
        except Exception:
            logger.exception("observability write failed")


def _safe_summary(summary: dict) -> dict:
    cleaned = {}
    for key, value in (summary or {}).items():
        if isinstance(value, (int, float, bool)) or value is None:
            cleaned[str(key)] = value
        elif isinstance(value, str):
            cleaned[str(key)] = LogRedactor().clean(value, 200)
        elif isinstance(value, list):
            cleaned[str(key)] = [LogRedactor().clean(str(item), 80) for item in value[:20]]
    return cleaned
