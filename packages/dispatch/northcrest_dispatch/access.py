"""Who may read the dispatch calendar and who may change it."""

from northcrest_team.permissions import Action, StaffPolicy


class DispatchAccess:
    """Owners, admins, and dispatchers manage the shared board. Technicians read their own jobs."""

    def __init__(self, policy: StaffPolicy | None = None) -> None:
        self._policy = policy or StaffPolicy()

    def can_manage(self, role: str) -> bool:
        return self._policy.allows(role, Action.MANAGE_SCHEDULE)

    def read_refusal(self, role: str) -> str | None:
        if self._policy.allows(role, Action.READ_SCHEDULE):
            return None
        return "Dispatch is not available for this role"

    def manage_refusal(self, role: str) -> str | None:
        if self.can_manage(role):
            return None
        return "Only an owner, an admin, or a dispatcher can change the schedule."

    def own_jobs_user(self, role: str, user_id: str) -> str | None:
        """A technician sees visits linked to their user. Every other reader sees the company."""
        if role == "technician":
            return user_id
        return None
