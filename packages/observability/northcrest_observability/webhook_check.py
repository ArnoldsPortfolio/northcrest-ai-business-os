"""Record whether webhook secrets are present. Names only, never values."""

import os
import time

from northcrest_observability.recorder import ObservabilityRecorder

_NAMES = (
    "SIGNALWIRE_SIGNING_KEY",
    "STRIPE_WEBHOOK_SECRET",
    "META_APP_SECRET",
    "META_VERIFY_TOKEN",
    "PUBLIC_BASE_URL",
)


class WebhookCheck:
    def run(self, recorder: ObservabilityRecorder) -> dict:
        started = time.monotonic()
        missing = [name for name in _NAMES if not os.environ.get(name, "").strip()]
        status = "ok" if not missing else "missing"
        summary = {"configured": len(_NAMES) - len(missing), "missing": missing}
        duration_ms = int((time.monotonic() - started) * 1000)
        recorder.run("webhook", "webhook_check", status, duration_ms, summary, "Webhook configuration check")
        recorder.prune()
        return {"status": status, **summary}
