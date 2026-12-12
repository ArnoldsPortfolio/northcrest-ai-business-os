"""Run one read-only tool and keep the rest queued."""

from northcrest_assistant.tools import ToolRunner

_TOOL_CAP = 6


class RunTool:
    def __init__(self, tools: ToolRunner) -> None:
        self._tools = tools

    def run(self, state: dict) -> dict:
        pending = list(state.get("pending") or [])
        if not pending:
            return {"pending": []}
        if int(state.get("tool_call_count") or 0) >= _TOOL_CAP:
            return {"pending": [], "stop_reason": "tool_budget"}
        call = pending[0]
        result = self._tools.run(str(call.get("name") or ""), dict(call.get("arguments") or {}))
        results = list(state.get("tool_results") or [])
        results.append({"name": call.get("name"), "result": result})
        return {
            "pending": pending[1:],
            "tool_results": results,
            "tool_call_count": int(state.get("tool_call_count") or 0) + 1,
        }
