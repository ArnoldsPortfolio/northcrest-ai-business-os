"""Tools a step may call. The allow-list is the module's. A spec cannot add one."""

from northcrest_harness.errors import HarnessRefused


class ToolRegistry:
    def __init__(self, allowed: tuple[str, ...], tools: dict[str, object]) -> None:
        self._allowed = set(allowed)
        self._tools = tools

    def require(self, name: str) -> object:
        if name not in self._allowed:
            raise HarnessRefused(f"{name} is not on this flow")
        tool = self._tools.get(name)
        if tool is None:
            raise HarnessRefused(f"{name} is not wired")
        return tool


class MockChannel:
    """Records an SMS, email, or call. It never opens a network socket."""

    def __init__(self, name: str, fail_times: int = 0) -> None:
        self.name = name
        self.fail_times = fail_times
        self.sent: list[dict] = []
        self._tries = 0

    def send(self, message: dict) -> dict:
        from northcrest_harness.errors import Retryable

        self._tries += 1
        if self._tries <= self.fail_times:
            raise Retryable(f"{self.name} unavailable")
        record = {key: value for key, value in message.items() if key != "tenant_id"}
        record["mocked"] = True
        record["channel"] = self.name
        self.sent.append(record)
        return {"id": f"mock-{self.name}-{len(self.sent)}", "mocked": True}


class MockWording:
    """One reply draft. No tools, no send."""

    def wording(self, name: str, service: str) -> str:
        who = name or "there"
        what = service or "your request"
        return f"Draft for {who} about {what}. A person must approve this."


class MemoryNotify:
    """Records an escalation task in the process. It does not page anyone."""

    def __init__(self) -> None:
        self.tasks: list[dict] = []

    def task(self, summary: dict) -> str:
        self.tasks.append(summary)
        return f"task-{len(self.tasks)}"


def default_tools() -> dict[str, object]:
    return {
        "SmsPort": MockChannel("sms"),
        "EmailPort": MockChannel("email"),
        "ModelPort": MockWording(),
        "NotifyPort": MemoryNotify(),
    }
