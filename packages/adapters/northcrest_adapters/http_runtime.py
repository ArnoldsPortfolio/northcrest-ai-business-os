"""Call the agent container. Tests use MockAgentRuntime instead."""

import httpx


class HttpAgentRuntime:
    def __init__(self, urls: dict[str, str]) -> None:
        self._urls = urls

    def execute(self, agent_key: str) -> dict:
        url = self._urls.get(agent_key)
        if not url:
            return {"agent_key": agent_key, "mode": "unconfigured", "isolated": False}
        response = httpx.post(f"{url.rstrip('/')}/run", json={"agent_key": agent_key}, timeout=2.0)
        response.raise_for_status()
        return response.json()
