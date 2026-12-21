"""Periodic webhook configuration check. Records names that are unset, never values."""

from northcrest_observability.recorder import ObservabilityRecorder
from northcrest_observability.webhook_check import WebhookCheck


def run_once(dsn: str) -> dict:
    return WebhookCheck().run(ObservabilityRecorder(dsn))
