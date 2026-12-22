"""Sales calendar reads Dispatch visits. Roles that cannot open Sales stay out."""

from datetime import datetime, timezone

import pytest
from northcrest_dispatch.service import DispatchCalendar
from northcrest_sales.appointments import SalesAppointments
from northcrest_sales.errors import SalesForbidden, SalesRejected


class MemoryStore:
    def tenant_view(self) -> dict:
        return {"timezone": "America/Los_Angeles", "dispatch_calendar": None}

    def jobs(self, start: datetime, end: datetime, only_user: str | None) -> list[dict]:
        self.only_user = only_user
        self.window = (start, end)
        return [
            {
                "id": "appt-1",
                "title": "AC diagnostic",
                "starts_at": datetime(2026, 12, 13, 17, tzinfo=timezone.utc),
                "ends_at": datetime(2026, 12, 13, 19, tzinfo=timezone.utc),
                "status": "booked",
                "technician_name": "Riley Brooks",
                "job_id": "job-1",
                "job_status": "scheduled",
                "priority": "standard",
                "contact_id": "contact-1",
                "contact_name": "Morgan Ellis",
                "lead_id": "lead-1",
                "job_type": "AC not cooling",
            }
        ]


def test_owner_reads_the_same_visit_dispatch_stores() -> None:
    store = MemoryStore()
    calendar = SalesAppointments(DispatchCalendar(store)).calendar("owner", "user-jordan", "2026-12-13", "day")
    assert store.only_user is None
    assert calendar["timezone"] == "America/Los_Angeles"
    visit = calendar["appointments"][0]
    assert visit["id"] == "appt-1"
    assert visit["contact_name"] == "Morgan Ellis"
    assert visit["lead_id"] == "lead-1"
    assert visit["job_type"] == "AC not cooling"
    assert visit["technician_name"] == "Riley Brooks"


def test_dispatcher_can_open_the_sales_calendar() -> None:
    calendar = SalesAppointments(DispatchCalendar(MemoryStore())).calendar("dispatcher", "user-casey", "2026-12-13", "week")
    assert calendar["appointments"][0]["id"] == "appt-1"


@pytest.mark.parametrize("role", ["technician", "admin", "platform_admin"])
def test_roles_that_cannot_open_sales_cannot_open_the_calendar(role: str) -> None:
    with pytest.raises(SalesForbidden):
        SalesAppointments(DispatchCalendar(MemoryStore())).calendar(role, "user-1", "2026-12-13", "day")


def test_a_bad_view_is_rejected() -> None:
    with pytest.raises(SalesRejected):
        SalesAppointments(DispatchCalendar(MemoryStore())).calendar("owner", "user-jordan", "2026-12-13", "year")
