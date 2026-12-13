"""Who may read the dispatch calendar and who may change it."""

READERS = frozenset({"owner", "dispatcher", "technician", "platform_admin"})
MANAGERS = frozenset({"owner", "dispatcher"})


class DispatchAccess:
    """Owners and dispatchers manage the shared board. Technicians read their own jobs."""

    def can_manage(self, role: str) -> bool:
        return role in MANAGERS

    def read_refusal(self, role: str) -> str | None:
        if role in READERS:
            return None
        return "Dispatch is not available for this role"

    def manage_refusal(self, role: str) -> str | None:
        if self.can_manage(role):
            return None
        return "Only an owner or a dispatcher can change the dispatch calendar"

    def own_jobs_user(self, role: str, user_id: str) -> str | None:
        """A technician sees visits linked to their user. Every other reader sees the company."""
        if role == "technician":
            return user_id
        return None
