"""Feature modules the harness runs. F1's existing graph stays where it is."""

from northcrest_harness.chain import ChainModule

from northcrest_workflows.flows.consent import ConsentModule
from northcrest_workflows.flows.escalation import EscalationModule
from northcrest_workflows.flows.retry_flow import RetryModule
from northcrest_workflows.flows.speed_to_lead import SpeedToLeadModule


def module_for(key: str) -> ChainModule:
    found = {
        "F2": SpeedToLeadModule,
        "F19": ConsentModule,
        "F22": EscalationModule,
        "F23": RetryModule,
    }.get(key)
    if found is None:
        raise KeyError(key)
    return found()
