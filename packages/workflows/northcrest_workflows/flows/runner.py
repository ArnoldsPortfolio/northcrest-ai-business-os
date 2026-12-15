"""Run one harness module inside the API process."""

from northcrest_harness.chain import ChainHarness
from northcrest_harness.events import RunResult
from northcrest_harness.registry import default_tools
from northcrest_harness.session import StaffSession

from northcrest_workflows.flows import module_for


def run_flow(key: str, payload: dict, session: StaffSession, tools: dict[str, object] | None = None) -> RunResult:
    module = module_for(key)
    return ChainHarness().run(module, payload, session, tools or default_tools())
