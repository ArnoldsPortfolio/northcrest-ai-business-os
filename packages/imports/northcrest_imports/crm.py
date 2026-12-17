"""Turn a CRM's contact records into the same CSV a person would export, so one pipeline checks everything."""

import csv
import io

from northcrest_imports.fields import STAGES, stage_word

HEADERS = ["First Name", "Last Name", "Email", "Phone", "Lead Status", "Zip Code", "Notes", "Customer ID"]


def hubspot_csv(records: list[dict]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(HEADERS)
    for item in records:
        notes = " · ".join(part for part in (f"Company: {item.get('company')}" if item.get("company") else "", item.get("message") or "") if part)
        writer.writerow(
            [
                item.get("firstname") or "",
                item.get("lastname") or "",
                item.get("email") or "",
                item.get("phone") or item.get("mobilephone") or "",
                _stage(item.get("hs_lead_status") or item.get("lifecyclestage") or ""),
                item.get("zip") or "",
                notes,
                f"hubspot-{item['id']}" if item.get("id") else "",
            ]
        )
    return out.getvalue()


def _stage(value: str) -> str:
    """A stage this app knows, or blank. HubSpot has statuses we have no match for, and one odd word must not fail a row."""
    word = stage_word(value)
    return word if word in STAGES else ""


def records_csv(records: list[dict], prefix: str) -> str:
    """Salesforce, Jobber and the like arrive as plain dicts (id, first, last, email, phone, stage, zip, notes, message)."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(HEADERS)
    for item in records:
        notes = " · ".join(part for part in (f"Company: {item.get('notes')}" if item.get("notes") else "", item.get("message") or "") if part)
        writer.writerow(
            [
                item.get("first") or "", item.get("last") or "", item.get("email") or "", item.get("phone") or "",
                _stage(item.get("stage") or ""), item.get("zip") or "", notes, f"{prefix}-{item['id']}" if item.get("id") else "",
            ]
        )  # fmt: skip
    return out.getvalue()
