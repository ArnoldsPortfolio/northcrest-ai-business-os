"""Run one read-only tool and keep the rest queued. The verifier runs first."""

import json

from northcrest_governance.service import GovernanceService

from northcrest_assistant.tools import ToolRunner

_TOOL_CAP = 6


class RunTool:
    def __init__(self, tools: ToolRunner, governance: GovernanceService | None = None) -> None:
        self._tools = tools
        self._governance = governance

    def run(self, state: dict) -> dict:
        pending = list(state.get("pending") or [])
        if not pending:
            return {"pending": []}
        if int(state.get("tool_call_count") or 0) >= _TOOL_CAP:
            return {"pending": [], "stop_reason": "tool_budget"}
        call = pending[0]
        name = str(call.get("name") or "")
        arguments = dict(call.get("arguments") or {})
        verdict = self._review(state, name, arguments)
        if verdict is not None and verdict.verdict != "pass":
            return self._refused(state, pending, name, verdict)
        result = self._execute(name, arguments, state)
        result = self._screen_result(result)
        results = list(state.get("tool_results") or [])
        results.append({"name": name, "result": result})
        trace = _trace(state, verdict.trace_line(name) if verdict is not None else f"pass {name}")
        return {
            "pending": pending[1:],
            "tool_results": results,
            "tool_call_count": int(state.get("tool_call_count") or 0) + 1,
            "verifier_trace": trace,
        }

    def _review(self, state: dict, name: str, arguments: dict):
        if self._governance is None:
            return None
        return self._governance.review_tool(
            name=name,
            role=str(state.get("role") or ""),
            arguments=arguments,
            schema=_schema(self._tools, name),
            session_tenant_id=str(state.get("session_tenant_id") or ""),
            text=str(state.get("user_text") or ""),
            fleet=state.get("fleet") or {},
            attempt=int(state.get("verifier_attempts") or 0),
            run_id=str(state.get("governance_run_id") or ""),
        )

    def _refused(self, state: dict, pending: list, name: str, verdict) -> dict:
        results = list(state.get("tool_results") or [])
        results.append({"name": name, "result": {"error": verdict.verdict, "reasons": list(verdict.reasons)}})
        update = {
            "tool_results": results,
            "tool_call_count": int(state.get("tool_call_count") or 0) + 1,
            "verifier_trace": _trace(state, verdict.trace_line(name)),
            "verifier_attempts": int(state.get("verifier_attempts") or 0) + 1,
            "pending": pending[1:],
        }
        if verdict.verdict == "block":
            update["pending"] = []
            update["verifier_blocked"] = True
            update["reply_text"] = "A person needs to review this. I did not run the action."
        return update

    def _execute(self, name: str, arguments: dict, state: dict) -> dict:
        if self._governance is not None and name in {"propose_banned_term", "propose_lesson", "flag_violation"}:
            return _proposal(self._governance, name, arguments)
        _ = state
        return self._tools.run(name, arguments)

    def _screen_result(self, result: dict) -> dict:
        if self._governance is None:
            return result
        screened = self._governance.screen_inbound(json.dumps(result, default=str), "tool")
        if screened.outcome in {"block", "quarantine"}:
            return {"error": screened.outcome, "threat_class": screened.threat_class}
        return result


def _schema(tools: ToolRunner, name: str) -> dict:
    for tool in tools.definitions():
        if tool.name == name:
            return tool.parameters
    return {}


def _trace(state: dict, line: str) -> list[str]:
    return [*list(state.get("verifier_trace") or []), line]


def _proposal(governance: GovernanceService, name: str, arguments: dict) -> dict:
    if name == "propose_banned_term":
        row = governance.propose_term("personal_assistant", str(arguments.get("term") or ""))
        return {"id": row.id, "status": row.status}
    if name == "propose_lesson":
        row = governance.propose_lesson(
            "personal_assistant",
            str(arguments.get("summary") or ""),
            str(arguments.get("rule") or ""),
        )
        return {"id": row.id, "status": row.status}
    row = governance.flag_violation(
        "personal_assistant",
        str(arguments.get("subject_agent") or ""),
        str(arguments.get("summary") or ""),
    )
    return {"id": row.id, "status": row.status}
