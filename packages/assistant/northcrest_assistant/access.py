"""Who may open the Personal Assistant Agent. Decisions and memory stay with the owner."""

CHAT_ROLES = frozenset({"owner", "dispatcher"})


class AssistantAccess:
    def can_chat(self, role: str) -> bool:
        return role in CHAT_ROLES

    def refusal(self, role: str) -> str | None:
        if self.can_chat(role):
            return None
        return "The Personal Assistant Agent is not available for this role"
