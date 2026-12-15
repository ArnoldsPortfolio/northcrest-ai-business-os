"""Job status updates. Technicians can change only the jobs assigned to them."""

from northcrest_team.errors import TeamForbidden, TeamNotFound, TeamRejected
from northcrest_team.permissions import Action, StaffPolicy
from northcrest_team.ports import JobRecords

JOB_STATUSES = {
    "en_route": "On the way",
    "arrived": "Arrived",
    "completed": "Finished",
}


class JobStatus:
    def __init__(self, policy: StaffPolicy | None = None) -> None:
        self._policy = policy or StaffPolicy()

    def list_jobs(self, role: str, user_id: str, records: JobRecords) -> list[dict]:
        if self._policy.allows(role, Action.VIEW_COMPANY_JOBS):
            return records.list_company()
        if self._policy.allows(role, Action.VIEW_ASSIGNED_JOBS):
            return records.list_assigned(user_id)
        raise TeamForbidden("You cannot view jobs.")

    def update(self, role: str, user_id: str, job_id: str, status: str, records: JobRecords) -> dict:
        self._policy.require(role, Action.UPDATE_JOB_STATUS)
        if status not in JOB_STATUSES:
            raise TeamRejected("Choose on the way, arrived, or finished.")
        job = records.get(job_id)
        if job is None:
            raise TeamNotFound("That job was not found.")
        if not self._assigned_or_company(role, user_id, job):
            raise TeamForbidden("You can update only jobs assigned to you.")
        records.set_status(job_id, status)
        return {"id": str(job["id"]), "status": status, "status_label": JOB_STATUSES[status]}

    def _assigned_or_company(self, role: str, user_id: str, job: dict) -> bool:
        if self._policy.allows(role, Action.UPDATE_ANY_JOB):
            return True
        return str(job.get("technician_user_id") or "") == user_id
