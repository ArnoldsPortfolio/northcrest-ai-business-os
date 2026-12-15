"""Who may record ad spend."""

MANAGERS = frozenset({"owner", "dispatcher"})


class SpendAccess:
    def refusal(self, role: str) -> str | None:
        if role in MANAGERS:
            return None
        return "Only an owner or a dispatcher can record ad spend"
