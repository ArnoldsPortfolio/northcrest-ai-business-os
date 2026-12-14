"""Step settings for one node on one tenant workflow. Tenant id is app_tenant()."""

import re
from typing import Self

from psycopg import Connection
from pydantic import BaseModel, Field, model_validator

from northcrest_workflows.diagrams import diagram_for
from northcrest_workflows.errors import WorkflowNotFound, WorkflowRejected
from northcrest_workflows.flow_graph import edges_for
from northcrest_workflows.store import WorkflowStore

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class StepSettingBody(BaseModel):
    email: str = ""
    timeframe: str = ""
    delay_seconds: int | None = Field(default=None)
    notes: str = ""
    tenant_id: str | None = None

    @model_validator(mode="after")
    def cleaned(self) -> Self:
        self.email = self.email.strip().lower()
        self.timeframe = " ".join(self.timeframe.split())
        self.notes = self.notes.strip()
        if len(self.email) > 200 or (self.email and _EMAIL.match(self.email) is None):
            raise ValueError("Email must be empty or a single address")
        if len(self.timeframe) > 40:
            raise ValueError("Timeframe must be 40 characters or fewer")
        if self.delay_seconds is not None and not 0 <= self.delay_seconds <= 2_592_000:
            raise ValueError("Delay must be between 0 and 2592000 seconds")
        if len(self.notes) > 500:
            raise ValueError("Notes must be 500 characters or fewer")
        return self


class StepSettings:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def read(self, workflow_id: str, node_key: str) -> dict:
        WorkflowStore(self._conn).get_workflow(workflow_id)
        diagram = _diagram(node_key)
        saved = self._rows(workflow_id, node_key)
        known = {step.id for step in diagram.steps}
        edges = [
            {"source": source, "target": target, "label": label}
            for source, target, label in edges_for(node_key)
            if source in known and target in known
        ]
        return {
            "node_key": diagram.node_key,
            "name": diagram.name,
            "image": diagram.image,
            "source": "engine" if node_key == "F1" else "diagram",
            "edges": edges,
            "steps": [_step(step, saved.get(step.id)) for step in diagram.steps],
        }

    def save(self, workflow_id: str, node_key: str, step_id: str, body: StepSettingBody) -> dict:
        WorkflowStore(self._conn).get_workflow(workflow_id)
        _known_step(node_key, step_id)
        self._conn.execute(
            _UPSERT,
            {
                "workflow_id": workflow_id,
                "node_key": node_key,
                "step_id": step_id,
                "email": body.email,
                "timeframe": body.timeframe,
                "delay_seconds": body.delay_seconds,
                "notes": body.notes,
            },
        )
        return _setting(step_id, body)

    def _rows(self, workflow_id: str, node_key: str) -> dict[str, dict]:
        rows = self._conn.execute(_LIST, {"workflow_id": workflow_id, "node_key": node_key}).fetchall()
        return {row["step_id"]: dict(row) for row in rows}


def _diagram(node_key: str):
    found = diagram_for(node_key)
    if found is None:
        raise WorkflowNotFound("Workflow diagram not found")
    return found


def _known_step(node_key: str, step_id: str) -> None:
    diagram = _diagram(node_key)
    if step_id not in {step.id for step in diagram.steps}:
        raise WorkflowRejected("That step is not on this diagram")


def _step(step, saved: dict | None) -> dict:
    return {
        "id": step.id,
        "kind": step.kind,
        "title": step.title,
        "x": step.x,
        "y": step.y,
        "w": step.w,
        "h": step.h,
        "setting": _from_row(step.id, saved),
    }


def _from_row(step_id: str, row: dict | None) -> dict:
    if row is None:
        return {"step_id": step_id, "email": "", "timeframe": "", "delay_seconds": None, "notes": ""}
    return {
        "step_id": step_id,
        "email": row["email"],
        "timeframe": row["timeframe"],
        "delay_seconds": row["delay_seconds"],
        "notes": row["notes"],
    }


def _setting(step_id: str, body: StepSettingBody) -> dict:
    return {
        "step_id": step_id,
        "email": body.email,
        "timeframe": body.timeframe,
        "delay_seconds": body.delay_seconds,
        "notes": body.notes,
    }


_LIST = """
SELECT step_id, email, timeframe, delay_seconds, notes
FROM workflow_step_settings
WHERE workflow_id = %(workflow_id)s AND node_key = %(node_key)s AND deleted_at IS NULL
"""

_UPSERT = """
INSERT INTO workflow_step_settings (
  tenant_id, workflow_id, node_key, step_id, email, timeframe, delay_seconds, notes
)
VALUES (
  app_tenant(), %(workflow_id)s, %(node_key)s, %(step_id)s, %(email)s, %(timeframe)s, %(delay_seconds)s, %(notes)s
)
ON CONFLICT (tenant_id, workflow_id, node_key, step_id) WHERE deleted_at IS NULL
DO UPDATE SET
  email = EXCLUDED.email,
  timeframe = EXCLUDED.timeframe,
  delay_seconds = EXCLUDED.delay_seconds,
  notes = EXCLUDED.notes
"""
