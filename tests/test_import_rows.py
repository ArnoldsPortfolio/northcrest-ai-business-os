"""Row checks for a spreadsheet. No database."""

from northcrest_imports.rows import ColumnMap, ContactDedupe, RowValidator


def test_tenant_and_consent_columns_are_not_fields() -> None:
    fields, claim, ignored = ColumnMap().apply(
        "leads",
        {"Name": "full_name"},
        {"Name": "Pat Lee", "tenant_id": "other", "consent": "yes"},
    )
    assert fields == {"full_name": "Pat Lee"}
    assert claim == "yes"
    assert "tenant_id" in ignored
    assert "consent" in ignored


def test_phone_with_a_leading_one_is_a_different_person() -> None:
    known = [{"id": "c1", "phone_key": "7025550101", "email_key": ""}]
    dedupe = ContactDedupe()
    matched, problem = dedupe.match("17025550101", "", known)
    assert matched == ""
    assert problem == ""
    same, _problem = dedupe.match("7025550101", "", known)
    assert same == "c1"


def test_lost_row_needs_a_reason() -> None:
    message = RowValidator("America/Los_Angeles").lead(
        {"full_name": "Pat", "phone": "7025550199", "stage": "lost", "lost_reason": ""}
    )
    assert "reason" in message
