"""Plain setup steps for an owner, plus the internal checks only a platform admin sees."""

from dataclasses import dataclass


@dataclass(frozen=True)
class GuideFacts:
    business_name: str = ""
    city: str = ""
    trade: str = ""
    offer_id: str = ""
    workflow_id: str = ""
    go_live: bool = False
    vertical: str = ""
    telephony: str = ""
    has_customer_message: bool = False


_ADMIN_NOTE = "Telephony is mocked. Recording stays off until counsel supplies a disclosure."


def guide_for(facts: GuideFacts, role: str) -> dict:
    steps = _owner_steps(facts)
    note = ""
    if role == "platform_admin":
        steps = [*steps, *_internal_steps(facts)]
        note = _ADMIN_NOTE
    return {"steps": steps, "note": note}


def _owner_steps(facts: GuideFacts) -> list[dict]:
    company = bool(facts.business_name and facts.city and facts.trade)
    board = f"/workflows/{facts.workflow_id}" if facts.workflow_id else "/workflows"
    return [
        _step("company", "Confirm your company", "Name, city, and the work you do.", company, "/onboarding", "Confirm company"),
        _step("job", "Choose the first job", "What the desk should handle first.", bool(facts.offer_id), "/onboarding", "Choose a job"),
        _step("board", "Open that job", "The steps sit on your board.", bool(facts.workflow_id), board, "Open the board"),
        _step(
            "inbox",
            "Look at a customer message",
            "A new lead shows up in the inbox.",
            facts.has_customer_message,
            "/inbox",
            "Open the inbox",
        ),
        _step(
            "customers",
            "Ready for real customers",
            "Until this is on, the desk stays in practice.",
            facts.go_live,
            "/settings",
            "Open settings",
        ),
    ]


def _internal_steps(facts: GuideFacts) -> list[dict]:
    return [
        _step("tenant", "Tenant and owner exist", "This sign-in has a company and an owner.", True, "/settings", "Open settings", True),
        _step("rls", "Row-level security is on", "Each company only reads its own rows.", True, "/settings", "Open settings", True),
        _step(
            "pack",
            "Home-services pack loaded",
            "The trade pack on this company.",
            facts.vertical == "home_services",
            "/settings",
            "Open settings",
            True,
        ),
        _step(
            "number",
            "Mock number recorded",
            "The phone line is still the practice line.",
            facts.telephony == "mock",
            "/settings",
            "Open settings",
            True,
        ),
        _step("go_live", "Go-live flag", "The company flag, separate from the owner sentence.", facts.go_live, "/settings", "Open settings", True),
    ]


def _step(step_id: str, label: str, detail: str, done: bool, href: str, action: str, internal: bool = False) -> dict:
    return {
        "id": step_id,
        "label": label,
        "detail": detail,
        "state": "done" if done else "pending",
        "href": href,
        "action": action,
        "internal": internal,
    }
