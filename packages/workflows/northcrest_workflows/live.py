"""Latest run, read for the canvas monitor. The tenant is the session tenant."""

_ALLOWED = frozenset({"running", "waiting", "succeeded", "failed", "dead_letter"})


def activity(run: dict | None) -> dict:
    if run is None:
        return {"run_id": None, "status": "idle", "demo": False, "steps": []}
    payload = run.get("input") or {}
    marks = _rows(run.get("steps") or [])
    _current(marks, run.get("status") or "", payload)
    _trace(marks, run.get("status") or "", run.get("output") or {})
    return {
        "run_id": str(run["id"]),
        "status": run.get("status") or "idle",
        "demo": bool(payload.get("demo")),
        "steps": [{"id": key, "status": value} for key, value in marks.items()],
    }


def demo_step(nodes: list[dict]) -> str:
    for node in nodes:
        if str(node.get("kind") or "") == "start":
            continue
        return str(node.get("id") or "")
    raise ValueError("Add a step before a demo run")


def _rows(steps: list[dict]) -> dict[str, str]:
    marks: dict[str, str] = {}
    for step in steps:
        status = str(step.get("status") or "")
        if status not in _ALLOWED:
            continue
        marks[str(step.get("instance_key") or "")] = status
    return {key: value for key, value in marks.items() if key}


def _current(marks: dict[str, str], status: str, payload: dict) -> None:
    if status != "running":
        return
    current = str(payload.get("current_step") or "")
    if not current:
        return
    chosen = str(payload.get("step_status") or "running")
    marks[current] = chosen if chosen in _ALLOWED else "running"


def _trace(marks: dict[str, str], status: str, output: dict) -> None:
    if status not in {"succeeded", "failed", "dead_letter"}:
        return
    recorded = "succeeded" if status == "succeeded" else "failed"
    for item in output.get("trace") or []:
        key = str(item)
        if key and key not in marks:
            marks[key] = recorded
