"""Who may import a spreadsheet."""

MANAGERS = frozenset({"owner", "dispatcher"})


class ImportAccess:
    def refusal(self, role: str) -> str | None:
        if role in MANAGERS:
            return None
        return "Only an owner or a dispatcher can import a spreadsheet"
