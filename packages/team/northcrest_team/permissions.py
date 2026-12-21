"""Staff actions. Unknown roles and unknown actions are refused."""

from enum import StrEnum

from northcrest_team.errors import TeamForbidden


class Action(StrEnum):
    LIST_TEAM = "team.list"
    INVITE = "team.invite"
    REVOKE_INVITE = "team.revoke"
    CHANGE_ROLE = "team.change_role"
    REMOVE_MEMBER = "team.remove"
    READ_LEADS = "leads.read"
    MANAGE_LEADS = "leads.manage"
    READ_SCHEDULE = "schedule.read"
    MANAGE_SCHEDULE = "schedule.manage"
    VIEW_COMPANY_JOBS = "jobs.view_company"
    VIEW_ASSIGNED_JOBS = "jobs.view_assigned"
    UPDATE_JOB_STATUS = "jobs.update_status"
    UPDATE_ANY_JOB = "jobs.update_any"
    READ_WORKFLOWS = "workflows.read"
    EDIT_WORKFLOWS = "workflows.edit"
    READ_FINANCIALS = "financials.read"
    USE_ASSISTANT = "assistant.use"
    READ_TEAM_THREADS = "team.threads.read"
    POST_TEAM_MESSAGE = "team.threads.post"
    CREATE_TEAM_CHANNEL = "team.channels.create"


_OFFICE = frozenset(
    {
        Action.READ_LEADS,
        Action.MANAGE_LEADS,
        Action.READ_SCHEDULE,
        Action.MANAGE_SCHEDULE,
        Action.VIEW_COMPANY_JOBS,
        Action.UPDATE_JOB_STATUS,
        Action.UPDATE_ANY_JOB,
        Action.READ_WORKFLOWS,
        Action.USE_ASSISTANT,
        Action.READ_TEAM_THREADS,
        Action.POST_TEAM_MESSAGE,
    }
)

_GRANTS: dict[str, frozenset[Action]] = {
    "owner": frozenset(Action),
    "admin": _OFFICE,
    "dispatcher": _OFFICE | frozenset({Action.EDIT_WORKFLOWS, Action.READ_FINANCIALS}),
    "technician": frozenset(
        {
            Action.READ_SCHEDULE,
            Action.VIEW_ASSIGNED_JOBS,
            Action.UPDATE_JOB_STATUS,
            Action.USE_ASSISTANT,
            Action.READ_TEAM_THREADS,
            Action.POST_TEAM_MESSAGE,
        }
    ),
    "platform_admin": frozenset(
        {
            Action.READ_LEADS,
            Action.READ_SCHEDULE,
            Action.VIEW_COMPANY_JOBS,
            Action.READ_WORKFLOWS,
            Action.EDIT_WORKFLOWS,
            Action.READ_FINANCIALS,
            Action.USE_ASSISTANT,
            Action.READ_TEAM_THREADS,
            Action.POST_TEAM_MESSAGE,
        }
    ),
}

_MESSAGES = {
    Action.LIST_TEAM: "Only an owner can see the team list.",
    Action.INVITE: "Only an owner can invite people.",
    Action.REVOKE_INVITE: "Only an owner can revoke an invitation.",
    Action.CHANGE_ROLE: "Only an owner can change roles.",
    Action.REMOVE_MEMBER: "Only an owner can remove someone.",
    Action.READ_LEADS: "You cannot open the lead list.",
    Action.MANAGE_LEADS: "You cannot change leads.",
    Action.READ_SCHEDULE: "The schedule is not available for this role.",
    Action.MANAGE_SCHEDULE: "Only an owner, an admin, or a dispatcher can change the schedule.",
    Action.VIEW_COMPANY_JOBS: "You cannot view every job.",
    Action.VIEW_ASSIGNED_JOBS: "You cannot view jobs.",
    Action.UPDATE_JOB_STATUS: "You cannot update job status.",
    Action.UPDATE_ANY_JOB: "You can update only jobs assigned to you.",
    Action.READ_WORKFLOWS: "Workflows are not available for this role.",
    Action.EDIT_WORKFLOWS: "Only an owner or a dispatcher can change workflows.",
    Action.READ_FINANCIALS: "You cannot open money records.",
    Action.USE_ASSISTANT: "The Personal Assistant Agent is not available for this role.",
    Action.READ_TEAM_THREADS: "You cannot open team threads.",
    Action.POST_TEAM_MESSAGE: "You cannot post on a team thread.",
    Action.CREATE_TEAM_CHANNEL: "Only an owner can add a channel.",
}


class StaffPolicy:
    """Deny by default. Owner has every action. Other roles have an explicit set."""

    def allows(self, role: str, action: Action) -> bool:
        return action in _GRANTS.get(role, frozenset())

    def require(self, role: str, action: Action) -> None:
        if self.allows(role, action):
            return
        raise TeamForbidden(_MESSAGES.get(action, "You cannot do that."))
