"""Plain-language first jobs. Each one points at a catalog graph the owner never sees by code."""

from dataclasses import dataclass

from northcrest_workflows.registry import production_registry

from northcrest_onboarding.errors import OnboardingRejected


@dataclass(frozen=True)
class PlainStep:
    title: str
    detail: str


@dataclass(frozen=True)
class TradeOption:
    id: str
    label: str


@dataclass(frozen=True)
class FirstOffer:
    id: str
    title: str
    summary: str
    catalog_node: str
    steps: tuple[PlainStep, ...]


TRADES: tuple[TradeOption, ...] = (
    TradeOption("landscaping", "Landscaping"),
    TradeOption("turf", "Turf and lawns"),
    TradeOption("pavers", "Pavers"),
    TradeOption("plumbing", "Plumbing"),
    TradeOption("electrical", "Electrical"),
    TradeOption("climate", "Heating and cooling"),
    TradeOption("other", "Something else"),
)

OFFERS: tuple[FirstOffer, ...] = (
    FirstOffer(
        "leads",
        "Answer and follow up with new leads",
        "When someone asks about a job, we take their details and get back to them.",
        "F1",
        (
            PlainStep("Someone reaches out", "A form on your site, a phone call, or a friend sends them your way."),
            PlainStep("We save the details", "Their name, phone, and what they need stay with your company."),
            PlainStep("We reply", "A text or an email, based on how they want to hear from you."),
            PlainStep("Your team sees it", "If a person should take it from here, it shows up for you."),
        ),
    ),
    FirstOffer(
        "visits",
        "Book the visit on your calendar",
        "When a customer is ready, we hold a time so two crews are not sent to the same hour.",
        "F5",
        (
            PlainStep("They pick a time", "A window that works for them and for a crew."),
            PlainStep("We hold that time", "Nobody else can take the same visit."),
            PlainStep("The crew gets the job", "Who is going, and when, is on the schedule."),
            PlainStep("The customer is reminded", "A note before the visit so they expect you."),
        ),
    ),
    FirstOffer(
        "bills",
        "Send the bill when the job is done",
        "After the work is finished, we write the bill and show what is still unpaid.",
        "F10",
        (
            PlainStep("The crew marks it done", "The visit closes when the work is finished."),
            PlainStep("We write the bill", "What was done, and what is owed."),
            PlainStep("The customer can pay", "They get a clear way to pay the balance."),
            PlainStep("You see what is open", "Paid and unpaid stay in one list."),
        ),
    ),
    FirstOffer(
        "reviews",
        "Ask happy customers for a review",
        "After a job is paid, we ask how it went. A poor rating stays private.",
        "F12",
        (
            PlainStep("We ask how it went", "A short note after the job is paid."),
            PlainStep("A good rating can be public", "They can share it where new customers look."),
            PlainStep("A poor rating stays private", "You hear about it first, so you can make it right."),
            PlainStep("You see the ones that need you", "Nothing unhappy is sent out on its own."),
        ),
    ),
)

_TRADE_IDS = {item.id for item in TRADES}


def public_trades() -> list[dict]:
    return [{"id": item.id, "label": item.label} for item in TRADES]


def public_offers() -> list[dict]:
    return [_public_offer(item) for item in OFFERS]


def require_offer(offer_id: str) -> FirstOffer:
    found = next((item for item in OFFERS if item.id == offer_id), None)
    if found is None:
        raise OnboardingRejected("Choose what to handle first.")
    return found


def clean_profile(name: str, city: str, trade: str) -> tuple[str, str, str]:
    cleaned_name = " ".join(name.split())
    cleaned_city = " ".join(city.split())
    cleaned_trade = trade.strip()
    if not cleaned_name or len(cleaned_name) > 80:
        raise OnboardingRejected("Add the business name.")
    if not cleaned_city or len(cleaned_city) > 80:
        raise OnboardingRejected("Add the city you work in.")
    if cleaned_trade not in _TRADE_IDS:
        raise OnboardingRejected("Choose what the company does.")
    return cleaned_name, cleaned_city, cleaned_trade


def graph_for(offer: FirstOffer) -> tuple[list[dict], list[dict]]:
    spec = production_registry().get(offer.catalog_node)
    if not spec.runnable:
        return [], []
    node = {
        "instance_key": "first",
        "node_key": offer.catalog_node,
        "config": {},
        "position_x": 120.0,
        "position_y": 80.0,
    }
    return [node], []


def _public_offer(offer: FirstOffer) -> dict:
    return {
        "id": offer.id,
        "title": offer.title,
        "summary": offer.summary,
        "steps": [{"title": step.title, "detail": step.detail} for step in offer.steps],
    }
