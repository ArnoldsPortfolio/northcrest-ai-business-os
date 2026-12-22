"""Sales reads the visits Dispatch already stores. There is no second calendar."""

from northcrest_dispatch.errors import DispatchForbidden, DispatchRejected

from northcrest_sales.access import SalesAccess
from northcrest_sales.errors import SalesForbidden, SalesRejected


class SalesAppointments:
    """Owner and dispatcher only. The visit rows come from DispatchCalendar.appointments."""

    def __init__(self, dispatch, access: SalesAccess | None = None) -> None:
        self._dispatch = dispatch
        self._access = access or SalesAccess()

    def calendar(self, role: str, user_id: str, anchor: str, view: str) -> dict:
        refusal = self._access.refusal(role)
        if refusal:
            raise SalesForbidden(refusal)
        try:
            board = self._dispatch.appointments(role, user_id, anchor, view)
        except DispatchForbidden as exc:
            raise SalesForbidden(str(exc)) from exc
        except DispatchRejected as exc:
            raise SalesRejected(str(exc)) from exc
        return {
            "timezone": board["timezone"],
            "anchor": board["anchor"],
            "view": board["view"],
            "window": board["window"],
            "appointments": [_public(row) for row in board["appointments"]],
        }


def _public(row: dict) -> dict:
    contact_name = str(row.get("contact_name") or "").strip()
    job_type = str(row.get("job_type") or row.get("title") or "").strip() or "Appointment"
    technician = str(row.get("technician_name") or "").strip()
    return {
        "id": str(row["id"]),
        "starts_at": row["starts_at"],
        "ends_at": row["ends_at"],
        "status": row.get("status") or "",
        "contact_id": _optional_id(row.get("contact_id")),
        "contact_name": contact_name,
        "lead_id": _optional_id(row.get("lead_id")),
        "job_type": job_type,
        "technician_name": technician,
    }


def _optional_id(value) -> str | None:
    if value is None or value == "":
        return None
    return str(value)
