"""Who may open the sales board."""

MANAGERS = frozenset({"owner", "dispatcher"})


class SalesAccess:
    """Owners and dispatchers work the board. Technicians do not."""

    def refusal(self, role: str) -> str | None:
        if role in MANAGERS:
            return None
        return "Sales is for the owner and the dispatcher"
