"""Who may read and change tenant workflows.

The tenant id is the session tenant. A platform admin manages workflows only
for that tenant, the same boundary as an owner. Module entitlements stay on
the platform route, which is the one call allowed to name another tenant.
"""

READERS = frozenset({"owner", "dispatcher", "platform_admin"})
MANAGERS = frozenset({"owner", "dispatcher", "platform_admin"})


def read_refusal(role: str) -> str | None:
    if role in READERS:
        return None
    return "Workflows are not available for this role"


def manage_refusal(role: str) -> str | None:
    if role in MANAGERS:
        return None
    return "Only an owner or a dispatcher can change workflows"
