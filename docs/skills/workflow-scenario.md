# Workflow scenario tests

Analogy: a flight simulator. You describe the day (events), the plane flies it, and the instructor checks the log. Nothing real leaves the ground.

Every domain workflow ships with at least one JSON scenario in `tests/scenarios/`. `tests/test_workflow_scenarios.py` runs every file there, so adding a file adds a test. The format is documented at the top of `packages/workflows/northcrest_workflows/engine/scenario.py`.

## Write one
1. Copy a close example from `tests/scenarios/` (`timeout_escalation.json` for people, `happy_path_gate.json` for approvals).
2. Put the workflow's steps under `workflow`, and a fake for each handler under `handlers` (`sends` records a message, `fails: 2` fails twice first, `crash_once` kills the process once).
3. List `events` in order: `start`, `advance_time`, `approve`, `reject`, `complete_task`, `edit_payload`, `pause`, `unpause`, `restart`, `tick`.
4. State `expect`: finished `steps` in order, `approvals` and their final status, `messages`, `tasks` (role, escalation history), `run_status`, `events_include` / `events_exclude`.

## Always cover
A normal run, a duplicate trigger, an expired approval, an edited payload, a missed SLA, a pause mid-run, and a crash with resume.

Run: `python -m pytest -q tests/test_workflow_scenarios.py`
