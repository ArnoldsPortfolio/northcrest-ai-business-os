"""Every JSON file in tests/scenarios/ is one workflow scenario. Add a file, get a test. The format is documented in engine/scenario.py."""

import json
from pathlib import Path

import pytest
from northcrest_workflows.engine.scenario import check

FILES = sorted((Path(__file__).parent / "scenarios").glob("**/*.json"))


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_scenario(path: Path) -> None:
    spec = json.loads(path.read_text())
    assert check(spec) == [], spec["name"]


def test_there_are_scenarios_for_every_required_case() -> None:
    names = {path.stem for path in FILES}
    assert {
        "crash_resume",
        "duplicate_trigger",
        "expiry_is_rejection",
        "edit_means_reapproval",
        "timeout_escalation",
        "kill_switch_mid_run",
        "retry_then_success",
    } <= names
