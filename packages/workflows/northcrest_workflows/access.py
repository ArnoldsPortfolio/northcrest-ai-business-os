"""Who may read and change tenant workflows."""

READERS = frozenset({"owner", "dispatcher", "platform_admin"})
MANAGERS = frozenset({"owner", "dispatcher"})


def read_refusal(role: str) -> str | None:
    if role in READERS:
        return None
    return "Workflows are not available for this role"


def manage_refusal(role: str) -> str | None:
    if role in MANAGERS:
        return None
    return "Only an owner or a dispatcher can change workflows"
