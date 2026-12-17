"""Preview, rehearse, and commit a spreadsheet. Never writes a consent grant."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from northcrest_core.consent import address_key

from northcrest_imports.access import ImportAccess
from northcrest_imports.errors import ImportForbidden, ImportRejected
from northcrest_imports.fields import PREVIEW_CAP, fields_for, guess_target, stage_word, suggest
from northcrest_imports.parse import FileParser
from northcrest_imports.rows import ColumnMap, ContactDedupe, RowValidator

UNDO_DAYS = 7
PROBLEM_CAP = 50


class ImportDesk:
    """One import. The store is already bound to the session tenant."""

    def __init__(self, store) -> None:
        self._store = store
        self._access = ImportAccess()
        self._parser = FileParser()
        self._map = ColumnMap()
        self._dedupe = ContactDedupe()

    def detect(self, role: str, filename: str, raw: bytes) -> dict:
        """What is in a file: each sheet, its columns, what kind of data it looks like, and our column guesses."""
        self._allow(role)
        found = []
        for sheet in self._parser.sheets(filename, raw):
            kind = guess_target(sheet["headers"])
            mapping = suggest(sheet["headers"], kind)
            found.append({**sheet, "target": kind, "mapping": mapping, "unmapped": [name for name in sheet["headers"] if name not in mapping]})
        return {"filename": filename, "sheets": found}

    def preview(self, role: str, filename: str, raw: bytes, target: str, mapping: dict[str, str] | None, sheet: int = 0) -> dict:
        self._allow(role)
        headers, rows, chosen = self._open(filename, raw, target, mapping, sheet)
        prepared = self._prepare(target, chosen, rows)
        return {
            "headers": headers,
            "mapping": chosen,
            "row_count": len(prepared),
            "summary": _summary(prepared),
            "error_count": sum(1 for row in prepared if row["outcome"] == "error"),
            "rows": prepared[:PREVIEW_CAP],
        }

    def dry_run(self, role: str, actor: str, filename: str, raw: bytes, target: str, mapping: dict[str, str] | None, sheet: int = 0) -> dict:
        self._allow(role)
        headers, rows, chosen = self._open(filename, raw, target, mapping, sheet)
        prepared = self._prepare(target, chosen, rows)
        content, mapped = _hashes(raw, {**chosen, "__sheet": sheet})
        batch_id = self._store.insert_batch(actor, target, "dry_run", content, mapped, len(raw), len(prepared))
        for row in prepared:
            self._store.insert_row(batch_id, row["row"], row["outcome"], row["message"], row["claim"], row["external_id"], row["payload"])
        self._store.audit(actor, "import.dry_run", batch_id)
        return {
            "batch_id": batch_id,
            "headers": headers,
            "mapping": chosen,
            "row_count": len(prepared),
            "summary": _summary(prepared),
            "problems": [{"row": row["row"], "message": row["message"]} for row in prepared if row["outcome"] != "valid"][:PROBLEM_CAP],
            "rows": prepared[:PREVIEW_CAP],
        }

    def commit(self, role: str, actor: str, batch_id: str) -> dict:
        self._allow(role)
        batch = self._store.batch(batch_id)
        if batch is None:
            raise ImportRejected("That import was not found.")
        if batch["status"] == "undone":
            raise ImportRejected("That import was undone. Check the file again to bring it in again.")
        if batch["status"] == "committed":
            return {"batch_id": batch_id, "replayed": True, "imported": 0}
        earlier = self._store.committed(batch["content_sha256"], batch["mapping_sha256"], batch["target"])
        if earlier:
            self._store.audit(actor, "import.commit", earlier["id"])
            return {"batch_id": earlier["id"], "replayed": True, "imported": 0}
        imported = self._write(batch_id, batch["target"], self._store.rows_for(batch_id))
        self._store.mark_committed(batch_id)
        self._store.audit(actor, "import.commit", batch_id)
        return {"batch_id": batch_id, "replayed": False, "imported": imported}

    def history(self, role: str) -> dict:
        self._allow(role)
        cutoff = datetime.now(UTC) - timedelta(days=UNDO_DAYS)
        items = [{**row, "id": str(row["id"]), "can_undo": row["status"] == "committed" and row["updated_at"] >= cutoff} for row in self._store.history()]
        return {"items": items, "undo_days": UNDO_DAYS}

    def undo(self, role: str, actor: str, batch_id: str) -> dict:
        self._allow(role)
        batch = self._store.batch_times(batch_id)
        if batch is None:
            raise ImportRejected("That import was not found.")
        if batch["status"] == "undone":
            raise ImportRejected("That import was already undone.")
        if batch["status"] != "committed":
            raise ImportRejected("That import was never saved, so there is nothing to undo.")
        if batch["updated_at"] < datetime.now(UTC) - timedelta(days=UNDO_DAYS):
            raise ImportRejected(f"Imports can be undone for {UNDO_DAYS} days. This one is older.")
        removed = self._store.undo_batch(batch_id)
        self._store.audit(actor, "import.undo", batch_id)
        return {"batch_id": batch_id, **removed}

    def _open(self, filename: str, raw: bytes, target: str, mapping: dict[str, str] | None, sheet: int = 0):
        try:
            fields_for(target)
        except ValueError as exc:
            raise ImportRejected("Choose leads or appointments.") from exc
        headers, rows = self._parser.parse(filename, raw, sheet)
        chosen = mapping or suggest(headers, target)
        return headers, rows, chosen

    def _prepare(self, target: str, mapping: dict[str, str], rows: list[dict]) -> list[dict]:
        checker = RowValidator(self._store.timezone_name())
        known = self._store.contacts()
        held: list[tuple[str, object, object]] = []
        prepared = []
        for number, raw in enumerate(rows, start=2):
            prepared.append(self._one(target, mapping, checker, known, held, number, raw))
        return prepared

    def _one(self, target, mapping, checker, known, held, number, raw) -> dict:
        fields, claim, _ignored = self._map.apply(target, mapping, raw)
        if fields.get("stage"):
            fields["stage"] = stage_word(fields["stage"])
        problem = checker.lead(fields) if target == "leads" else checker.visit(fields)
        external = fields.get("external_id") or ""
        if problem:
            return _row(number, "error", problem, claim, external, fields)
        if target == "appointments":
            return self._visit(checker, known, held, number, fields, claim, external)
        contact_id, clash = self._dedupe.match(fields.get("phone", ""), fields.get("email", ""), known)
        if clash:
            return _row(number, "error", clash, claim, external, fields)
        person = "existing" if contact_id and not contact_id.startswith("file-") else "repeat" if contact_id else "new"
        if not contact_id:
            contact_id = f"file-{number}"
            known.append(_memory_contact(contact_id, fields))
        payload = {**fields, "contact_id": contact_id}
        return {**_row(number, "valid", "", claim, external, payload), "person": person}

    def _visit(self, checker, known, held, number, fields, claim, external) -> dict:
        techs = self._store.technicians(fields["technician_name"])
        if len(techs) != 1:
            message = "No technician has that name." if not techs else "More than one technician has that name."
            return _row(number, "error", message, claim, external, fields)
        start = checker.when(fields["starts_at"])
        end = checker.when(fields["ends_at"])
        status = (fields.get("status") or "booked").strip().lower()
        if status in {"held", "booked", "in_progress"} and _overlaps(held, techs[0], start, end):
            return _row(number, "conflict", "This overlaps another row in the file.", claim, external, fields)
        existing = self._store.overlapping(techs[0], start, end) if status in {"held", "booked", "in_progress"} else ""
        if existing:
            return _row(number, "conflict", "This overlaps a visit already on the calendar.", claim, external, fields)
        contact_id, clash = self._dedupe.match(fields.get("phone", ""), fields.get("email", ""), known)
        if clash:
            return _row(number, "error", clash, claim, external, fields)
        held.append((techs[0], start, end))
        payload = {**fields, "technician_id": techs[0], "contact_id": contact_id, "starts_at": start.isoformat(), "ends_at": end.isoformat()}
        return _row(number, "valid", "", claim, external, payload)

    def _write(self, batch_id: str, target: str, rows: list[dict]) -> int:
        if target == "appointments":
            return self._write_visits(batch_id, rows)
        return self._write_leads(batch_id, rows)

    def _write_leads(self, batch_id: str, rows: list[dict]) -> int:
        known = self._store.contacts()
        written = 0
        file_ids: dict[str, str] = {}
        for row in rows:
            if row["outcome"] != "valid":
                continue
            payload = row["payload"] if isinstance(row["payload"], dict) else json.loads(row["payload"])
            contact_id = self._contact(batch_id, payload, known, file_ids)
            external = payload.get("external_id") or f"import-{batch_id}-{row['row_number']}"
            lead_id = self._store.insert_lead(contact_id, payload, external, batch_id)
            if lead_id is None:
                continue
            if (payload.get("stage") or "").lower() == "won" and payload.get("quote_total"):
                self._store.insert_won_quote(contact_id, lead_id, _amount(payload["quote_total"]))
            written += 1
        return written

    def _write_visits(self, batch_id: str, rows: list[dict]) -> int:
        written = 0
        checker = RowValidator(self._store.timezone_name())
        for row in rows:
            if row["outcome"] != "valid":
                continue
            payload = row["payload"] if isinstance(row["payload"], dict) else json.loads(row["payload"])
            contact = payload.get("contact_id") or None
            saved = self._store.insert_visit(
                contact,
                payload["technician_id"],
                checker.when(payload["starts_at"]),
                checker.when(payload["ends_at"]),
                payload.get("title") or "",
                (payload.get("status") or "booked").lower(),
                batch_id,
            )
            if saved:
                written += 1
        return written

    def _contact(self, batch_id: str, payload: dict, known: list[dict], file_ids: dict[str, str]) -> str:
        hinted = str(payload.get("contact_id") or "")
        if hinted in file_ids:
            return file_ids[hinted]
        if hinted and not hinted.startswith("file-"):
            return hinted
        external = payload.get("external_id") or f"import-contact-{uuid4()}"
        created = self._store.insert_contact(
            payload.get("full_name") or "Imported",
            payload.get("phone") or "",
            payload.get("email") or "",
            external,
            batch_id,
        )
        known.append(_memory_contact(created, payload))
        if hinted:
            file_ids[hinted] = created
        return created

    def _allow(self, role: str) -> None:
        refusal = self._access.refusal(role)
        if refusal:
            raise ImportForbidden(refusal)


def _hashes(raw: bytes, mapping: dict) -> tuple[str, str]:
    content = hashlib.sha256(raw).hexdigest()
    mapped = hashlib.sha256(json.dumps(mapping, sort_keys=True).encode()).hexdigest()
    return content, mapped


def _row(number: int, outcome: str, message: str, claim: str, external: str, payload: dict) -> dict:
    return {
        "row": number,
        "outcome": outcome,
        "message": message,
        "claim": claim,
        "external_id": external,
        "payload": payload,
    }


def _memory_contact(contact_id: str, fields: dict) -> dict:
    return {
        "id": contact_id,
        "phone_key": address_key("sms", fields.get("phone") or ""),
        "email_key": address_key("email", fields.get("email") or ""),
    }


def _overlaps(held: list[tuple], technician_id: str, start, end) -> bool:
    for tech, existing_start, existing_end in held:
        if tech == technician_id and existing_start < end and existing_end > start:
            return True
    return False


def _amount(value: str) -> str:
    return str(Decimal(value.replace("$", "").replace(",", "").strip()))


def _summary(prepared: list[dict]) -> dict:
    """Plain counts for the check screen. Rows that need a fix are skipped on save."""
    ready = [row for row in prepared if row["outcome"] == "valid"]
    return {
        "rows": len(prepared),
        "ready": len(ready),
        "needs_fix": len(prepared) - len(ready),
        "new_people": sum(1 for row in ready if row.get("person") == "new"),
        "existing_people": sum(1 for row in ready if row.get("person") == "existing"),
        "repeat_rows": sum(1 for row in ready if row.get("person") == "repeat"),
    }
