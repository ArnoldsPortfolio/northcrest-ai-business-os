"""One dashboard payload for the platform admin. Health, funnel, SMS, and logs."""

import os
import time

from northcrest_db.observability_dashboard import ObservabilityDashboardStore
from northcrest_db.observability_store import ObservabilityStore

from northcrest_observability.railway import RailwayDeploy
from northcrest_observability.recorder import ObservabilityRecorder
from northcrest_observability.retention import RetentionWindow

STARTED_AT = time.monotonic()


class ObservabilitySnapshot:
    def __init__(
        self,
        platform_dsn: str,
        dashboard: ObservabilityDashboardStore | None = None,
        events: ObservabilityStore | None = None,
        railway: RailwayDeploy | None = None,
    ) -> None:
        self._dashboard = dashboard or ObservabilityDashboardStore(platform_dsn)
        self._events = events or ObservabilityStore(platform_dsn)
        self._railway = railway or RailwayDeploy()
        self._retention = RetentionWindow()

    def build(self, level: str = "", category: str = "") -> dict:
        ObservabilityRecorder("", store=self._events).prune()
        sms = self._dashboard.sms()
        sms["reminder_holds"] = self._events.reminder_holds()
        counts = self._events.error_counts()
        return {
            "health": self._health(),
            "funnel": self._dashboard.funnel(),
            "sms": sms,
            "errors": {
                **counts,
                "recent": self._events.recent(level=level, category=category, runs=False),
                "runs": self._events.recent(level=level, category=category, runs=True),
            },
            "retention_days": self._retention.days(),
        }

    def _health(self) -> dict:
        version = _version()
        return {
            "version": version,
            "commit": version,
            "environment": os.environ.get("NORTHCREST_ENV", "local"),
            "uptime_seconds": int(time.monotonic() - STARTED_AT),
            "railway": self._railway.snapshot(),
        }


def _version() -> str:
    named = os.environ.get("NORTHCREST_VERSION", "").strip()
    if named:
        return named
    commit = os.environ.get("NORTHCREST_COMMIT", "").strip() or os.environ.get("RAILWAY_GIT_COMMIT_SHA", "").strip()
    return commit or "dev"
