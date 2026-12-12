"""In-process stand-in for a per-agent sandbox."""


class MockAgentRuntime:
    def execute(self, agent_key: str) -> dict:
        return {"agent_key": agent_key, "mode": "in_process_mock", "isolated": False}
