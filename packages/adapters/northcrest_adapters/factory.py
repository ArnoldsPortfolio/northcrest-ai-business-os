"""Pick the agent runtime from the environment. Default is in-process."""

import os

from northcrest_adapters.http_runtime import HttpAgentRuntime
from northcrest_adapters.runtime import MockAgentRuntime

_KEYS = (
    "supervisor",
    "intake",
    "qualification",
    "scheduling",
    "quoting",
    "follow_up",
    "crm_sync",
    "payments",
    "reviews",
    "escalation",
    "manager_summary",
    "campaign",
    "hr",
)


def build_runtime() -> MockAgentRuntime | HttpAgentRuntime:
    if os.environ.get("AGENT_RUNTIME") != "http":
        return MockAgentRuntime()
    urls = {key: os.environ[f"AGENT_URL_{key.upper()}"] for key in _KEYS if os.environ.get(f"AGENT_URL_{key.upper()}")}
    return HttpAgentRuntime(urls)
