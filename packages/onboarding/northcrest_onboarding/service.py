"""Owner setup. Writes the company name, then the first workflow, for the session tenant only."""

from collections.abc import Callable

from northcrest_workflows.service import create_workflow

from northcrest_onboarding.errors import OnboardingForbidden, OnboardingRejected
from northcrest_onboarding.offers import clean_profile, graph_for, public_offers, public_trades, require_offer
from northcrest_onboarding.store import OnboardingStore


class OnboardingService:
    def __init__(self, store: OnboardingStore, conn=None, create: Callable = create_workflow) -> None:
        self._store = store
        self._conn = conn
        self._create = create

    def read(self) -> dict:
        return self._present(self._store.read())

    def save_profile(self, role: str, name: str, city: str, trade: str) -> dict:
        self._owner(role)
        self._still_open(self._store.read())
        cleaned = clean_profile(name, city, trade)
        self._store.rename(cleaned[0], cleaned[1], cleaned[2])
        saved = self._store.save_profile(cleaned[0], cleaned[1], cleaned[2])
        if saved is None:
            raise OnboardingRejected("Setup is already finished.")
        return self._present(saved)

    def save_choice(self, role: str, offer_id: str) -> dict:
        self._owner(role)
        row = self._store.read()
        self._still_open(row)
        self._require_profile(row)
        offer = require_offer(offer_id)
        saved = self._store.save_choice(offer.id)
        if saved is None:
            raise OnboardingRejected("Confirm the company details first.")
        return self._present(saved)

    def finish(self, role: str, user_id: str) -> dict:
        self._owner(role)
        row = self._store.read()
        if row and row["status"] == "completed" and row["workflow_id"]:
            return self._present(row)
        self._still_open(row)
        self._require_profile(row)
        offer = require_offer((row or {}).get("offer_id") or "")
        created = self._create(self._conn, offer.title, *graph_for(offer), user_id)
        saved = self._store.complete(offer.id, str(created["id"]))
        if saved is None:
            raise OnboardingRejected("Confirm the company details first.")
        return self._present(saved)

    def skip(self, role: str) -> dict:
        self._owner(role)
        row = self._store.read()
        if row and row["status"] == "completed":
            return self._present(row)
        saved = self._store.skip()
        if saved is None:
            raise OnboardingRejected("Setup is already finished.")
        return self._present(saved)

    def reopen(self, role: str) -> dict:
        self._owner(role)
        row = self._store.read()
        if row is None or row["status"] == "needed":
            return self._present(row)
        if row["status"] == "completed":
            raise OnboardingRejected("Setup is already finished.")
        saved = self._store.reopen()
        if saved is None:
            raise OnboardingRejected("Setup was skipped. Start it again from the desk.")
        return self._present(saved)

    def _present(self, row: dict | None) -> dict:
        saved_name = str((row or {}).get("business_name") or "")
        return {
            "status": (row or {}).get("status") or "needed",
            "profile": {
                "business_name": saved_name or self._store.tenant_name(),
                "city": (row or {}).get("city") or "",
                "trade": (row or {}).get("trade") or "",
            },
            "trades": public_trades(),
            "offers": public_offers(),
            "offer_id": (row or {}).get("offer_id") or "",
            "workflow_id": str((row or {}).get("workflow_id") or ""),
        }

    def _owner(self, role: str) -> None:
        if role == "owner":
            return
        raise OnboardingForbidden("Only the owner can set this up.")

    def _still_open(self, row: dict | None) -> None:
        if row is None:
            return
        if row["status"] == "completed":
            raise OnboardingRejected("Setup is already finished.")
        if row["status"] == "skipped":
            raise OnboardingRejected("Setup was skipped. Start it again from the desk.")

    def _require_profile(self, row: dict | None) -> None:
        if row and row.get("business_name") and row.get("city") and row.get("trade"):
            return
        raise OnboardingRejected("Confirm the company details first.")
