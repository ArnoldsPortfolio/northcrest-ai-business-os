"""Who may open the Personal Assistant Agent. Decisions and memory stay with the owner."""

from northcrest_team.permissions import Action, StaffPolicy


class AssistantAccess:
    def __init__(self, policy: StaffPolicy | None = None) -> None:
        self._policy = policy or StaffPolicy()

    def can_chat(self, role: str) -> bool:
        return self._policy.allows(role, Action.USE_ASSISTANT)

    def refusal(self, role: str) -> str | None:
        if self.can_chat(role):
            return None
        return "The Personal Assistant Agent is not available for this role"
