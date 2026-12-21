"""Pick dry-run or live SignalWire adapters. Paid purchases stay off unless SIGNALWIRE_LIVE_PROVISIONING=1."""

from __future__ import annotations

import os

from northcrest_core.sms import SmsSendError
from northcrest_core.sms_onboarding import OnboardingRejected, live_provisioning_enabled

from northcrest_adapters.dry_run_compliance import DryRunComplianceRegistration
from northcrest_adapters.dry_run_numbers import DryRunNumberProvisioning
from northcrest_adapters.signalwire_compliance import SignalWireComplianceRegistration
from northcrest_adapters.signalwire_http import SignalWireHttp
from northcrest_adapters.signalwire_numbers import SignalWireNumberProvisioning
from northcrest_adapters.signalwire_sms import SignalWireSms, space_host


def number_provisioner():
    live = _live_http()
    if live is None:
        return DryRunNumberProvisioning()
    http, project = live
    return SignalWireNumberProvisioning(http, project)


def compliance_registrar():
    live = _live_http()
    if live is None:
        return DryRunComplianceRegistration()
    http, project = live
    return SignalWireComplianceRegistration(http, project)


def _live_http() -> tuple[SignalWireHttp, str] | None:
    if not live_provisioning_enabled():
        return None
    ready = SignalWireSms.from_env()
    if ready is None:
        raise OnboardingRejected("Live number provisioning is on, but SignalWire keys are not set.")
    project = os.environ.get("SIGNALWIRE_PROJECT_ID", "").strip()
    token = os.environ.get("SIGNALWIRE_API_TOKEN", "").strip()
    space = os.environ.get("SIGNALWIRE_SPACE", "").strip()
    try:
        host = space_host(space)
    except SmsSendError as exc:
        raise OnboardingRejected(str(exc)) from exc
    return SignalWireHttp(project, token, host), project
