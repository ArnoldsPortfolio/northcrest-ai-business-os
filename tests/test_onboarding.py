"""Plain-language first jobs, and the service that saves them for one company."""

import json

import pytest
from northcrest_onboarding.errors import OnboardingForbidden, OnboardingRejected
from northcrest_onboarding.offers import OFFERS, graph_for, public_offers, require_offer
from northcrest_onboarding.service import OnboardingService
from northcrest_workflows.catalog_data import CATALOG

_BANNED = ("tenant", "webhook", "node", "langgraph", "catalog", "endpoint")


class FakeStore:
    def __init__(self) -> None:
        self.row: dict | None = None
        self.names: list[tuple[str, str, str]] = []

    def read(self) -> dict | None:
        return None if self.row is None else dict(self.row)

    def tenant_name(self) -> str:
        return "Silver Mesa Landscapes"

    def rename(self, name: str, city: str, trade: str) -> None:
        self.names.append((name, city, trade))

    def save_profile(self, name: str, city: str, trade: str) -> dict:
        self.row = {
            "status": "needed",
            "business_name": name,
            "city": city,
            "trade": trade,
            "offer_id": (self.row or {}).get("offer_id") or "",
            "workflow_id": "",
        }
        return dict(self.row)

    def save_choice(self, offer_id: str) -> dict:
        self.row = {**(self.row or {}), "offer_id": offer_id}
        return dict(self.row)

    def skip(self) -> dict:
        base = self.row or {"business_name": "", "city": "", "trade": "", "offer_id": "", "workflow_id": ""}
        self.row = {**base, "status": "skipped"}
        return dict(self.row)

    def reopen(self) -> dict:
        self.row = {**(self.row or {}), "status": "needed"}
        return dict(self.row)

    def complete(self, offer_id: str, workflow_id: str) -> dict:
        self.row = {**(self.row or {}), "status": "completed", "offer_id": offer_id, "workflow_id": workflow_id}
        return dict(self.row)


def test_offers_stay_in_plain_words_and_point_at_the_catalog() -> None:
    keys = {meta.id for meta in CATALOG}
    spoken = json.dumps(public_offers()).lower()
    for word in _BANNED:
        assert word not in spoken
    assert "f1" not in spoken
    assert "f5" not in spoken
    for offer in OFFERS:
        assert offer.catalog_node in keys
    leads = require_offer("leads")
    nodes, edges = graph_for(leads)
    assert nodes[0]["node_key"] == "F1"
    assert edges == []
    assert graph_for(require_offer("visits")) == ([], [])


def test_read_prefills_the_company_name_until_the_owner_confirms_it() -> None:
    service = OnboardingService(FakeStore())
    body = service.read()
    assert body["status"] == "needed"
    assert body["profile"]["business_name"] == "Silver Mesa Landscapes"
    assert body["profile"]["city"] == ""
    assert {item["id"] for item in body["trades"]} >= {"landscaping", "turf", "pavers"}
    assert "catalog_node" not in json.dumps(body)


def test_owner_confirms_the_company_then_finishes_once() -> None:
    store = FakeStore()
    created: list[dict] = []

    def _create(_conn, name, nodes, edges, actor):
        created.append({"name": name, "nodes": nodes, "edges": edges, "actor": actor})
        return {"id": "wf-silver"}

    service = OnboardingService(store, create=_create)
    saved = service.save_profile("owner", "  Silver Mesa Landscapes  ", "Las Vegas", "landscaping")
    assert saved["profile"]["business_name"] == "Silver Mesa Landscapes"
    assert saved["profile"]["city"] == "Las Vegas"
    assert store.names == [("Silver Mesa Landscapes", "Las Vegas", "landscaping")]
    chosen = service.save_choice("owner", "leads")
    assert chosen["offer_id"] == "leads"
    finished = service.finish("owner", "user-drew")
    assert finished["status"] == "completed"
    assert finished["workflow_id"] == "wf-silver"
    assert created[0]["name"] == "Answer and follow up with new leads"
    assert created[0]["nodes"][0]["node_key"] == "F1"
    service.finish("owner", "user-drew")
    assert len(created) == 1


def test_a_dispatcher_cannot_change_setup() -> None:
    service = OnboardingService(FakeStore())
    with pytest.raises(OnboardingForbidden):
        service.skip("dispatcher")


def test_blank_city_and_unknown_job_are_refused() -> None:
    service = OnboardingService(FakeStore())
    with pytest.raises(OnboardingRejected, match="city"):
        service.save_profile("owner", "Silver Mesa Landscapes", "  ", "landscaping")
    service.save_profile("owner", "Silver Mesa Landscapes", "Las Vegas", "pavers")
    with pytest.raises(OnboardingRejected, match="handle first"):
        service.save_choice("owner", "not-a-job")


def test_skip_hides_setup_until_the_owner_starts_again() -> None:
    store = FakeStore()
    service = OnboardingService(store)
    assert service.skip("owner")["status"] == "skipped"
    with pytest.raises(OnboardingRejected, match="skipped"):
        service.save_profile("owner", "Silver Mesa Landscapes", "Las Vegas", "turf")
    assert service.reopen("owner")["status"] == "needed"
    service.save_profile("owner", "Silver Mesa Landscapes", "Las Vegas", "turf")
    service.save_choice("owner", "reviews")

    def _create(_conn, name, nodes, _edges, _actor):
        assert nodes == []
        assert name == "Ask happy customers for a review"
        return {"id": "wf-reviews"}

    finished = OnboardingService(store, create=_create).finish("owner", "user-drew")
    assert finished["workflow_id"] == "wf-reviews"
    with pytest.raises(OnboardingRejected, match="finished"):
        service.reopen("owner")
