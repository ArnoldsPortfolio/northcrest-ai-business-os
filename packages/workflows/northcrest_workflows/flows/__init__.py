"""Feature modules the harness runs. F1's existing graph stays where it is."""

from northcrest_harness.chain import ChainModule

from northcrest_workflows.flows.booking import BookingModule
from northcrest_workflows.flows.campaign import CampaignModule
from northcrest_workflows.flows.collections import CollectionsModule
from northcrest_workflows.flows.consent import ConsentModule
from northcrest_workflows.flows.deletion import DeletionModule
from northcrest_workflows.flows.deposit import DepositModule
from northcrest_workflows.flows.digest import DigestModule
from northcrest_workflows.flows.dispatch import DispatchModule
from northcrest_workflows.flows.escalation import EscalationModule
from northcrest_workflows.flows.finance import FinanceModule
from northcrest_workflows.flows.follow_up import FollowUpModule
from northcrest_workflows.flows.hiring import HiringModule
from northcrest_workflows.flows.invoice import InvoiceModule
from northcrest_workflows.flows.onboarding import OnboardingModule
from northcrest_workflows.flows.qualification import QualificationModule
from northcrest_workflows.flows.quoting import QuotingModule
from northcrest_workflows.flows.referral import ReferralModule
from northcrest_workflows.flows.reminders import ReminderModule
from northcrest_workflows.flows.retry_flow import RetryModule
from northcrest_workflows.flows.reviews import ReviewModule
from northcrest_workflows.flows.routing import RoutingModule
from northcrest_workflows.flows.speed_to_lead import SpeedToLeadModule

_MODULES: dict[str, type[ChainModule]] = {
    "F1": RoutingModule,
    "F2": SpeedToLeadModule,
    "F4": QualificationModule,
    "F5": BookingModule,
    "F6": ReminderModule,
    "F7": QuotingModule,
    "F8": DepositModule,
    "F9": DispatchModule,
    "F10": InvoiceModule,
    "F11": CollectionsModule,
    "F12": ReviewModule,
    "F13": FollowUpModule,
    "F14": ReferralModule,
    "F15": CampaignModule,
    "F16": FinanceModule,
    "F17": HiringModule,
    "F18": OnboardingModule,
    "F19": ConsentModule,
    "F20": DeletionModule,
    "F21": DigestModule,
    "F22": EscalationModule,
    "F23": RetryModule,
}


def module_for(key: str) -> ChainModule:
    found = _MODULES.get(key)
    if found is None:
        raise KeyError(key)
    return found()
