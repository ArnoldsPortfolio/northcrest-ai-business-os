"""Live status and a labeled demo run. Tests do not need a database."""

from northcrest_workflows.live import activity, demo_step


def test_no_run_is_idle() -> None:
    assert activity(None) == {"run_id": None, "status": "idle", "demo": False, "steps": []}


def test_a_running_demo_marks_only_the_current_step() -> None:
    shown = activity(
        {
            "id": "run-1",
            "status": "running",
            "input": {"demo": True, "label": "Demo run", "current_step": "n1", "step_status": "running"},
            "output": {},
            "steps": [],
        }
    )
    assert shown["demo"] is True
    assert shown["steps"] == [{"id": "n1", "status": "running"}]


def test_a_finished_trace_marks_those_steps_succeeded() -> None:
    shown = activity({"id": "run-2", "status": "succeeded", "input": {}, "output": {"trace": ["s", "n1"]}, "steps": []})
    assert {item["id"]: item["status"] for item in shown["steps"]} == {"s": "succeeded", "n1": "succeeded"}


def test_demo_step_skips_the_start() -> None:
    assert demo_step([{"id": "s", "kind": "start"}, {"id": "n1", "kind": "action"}]) == "n1"
