from decimal import Decimal

from northcrest_assistant import desk_intake


def test_contact_needs_a_name_and_a_sane_email() -> None:
    assert "name" in desk_intake.clean_contact({})[1]
    assert "email" in desk_intake.clean_contact({"name": "A", "email": "x"})[1]
    fields, reason = desk_intake.clean_contact({"name": " Pat  Lee ", "email": "PAT@Example.com", "company": "Lee Co"})
    assert reason == "" and fields["name"] == "Pat Lee" and fields["email"] == "pat@example.com" and fields["company"] == "Lee Co"


def test_company_defaults_and_deal_value() -> None:
    fields, reason = desk_intake.clean_company({"name": "Fox Dental", "deal_value": "$12,500"})
    assert reason == "" and fields["stage"] == "New" and fields["deal_value"] == Decimal("12500.00")
    assert "deal value" in desk_intake.clean_company({"name": "A", "deal_value": "lots"})[1]


def test_task_time_is_read_in_the_company_zone() -> None:
    fields, reason = desk_intake.clean_task({"title": "Call back", "due_at": "2026-12-18T09:00:00"}, "America/Los_Angeles")
    assert reason == "" and fields["due_at"].utcoffset().total_seconds() == -8 * 3600
    assert desk_intake.clean_task({"title": "No due"}, "UTC")[0]["due_at"] is None
    assert "due" in desk_intake.clean_task({"title": "x", "due_at": "soon"}, "UTC")[1]


def test_quote_total_comes_from_the_lines() -> None:
    fields, reason = desk_intake.clean_quote(
        {
            "title": "Furnace",
            "customer": "Pat",
            "lines": [{"description": "Unit", "qty": 1, "unit_price": 4000}, {"description": "Labor", "qty": 2, "unit_price": 250}],
        }
    )
    assert reason == "" and fields["total"] == Decimal("4500.00") and len(fields["lines"]) == 2
    only_total, _ = desk_intake.clean_quote({"title": "Tune-up", "customer": "Pat", "total": 120})
    assert only_total["lines"][0]["unit_price"] == Decimal("120.00")
    assert "items" in desk_intake.clean_quote({"title": "x", "customer": "Pat"})[1]


def test_invoice_needs_an_amount() -> None:
    assert "amount" in desk_intake.clean_invoice({"customer": "Pat"})[1]
    fields, _ = desk_intake.clean_invoice({"customer": "Pat", "total": 99, "due_on": "2026-12-30"})
    assert fields["total"] == Decimal("99.00") and fields["due_on"].isoformat() == "2026-12-30"


def test_goal_defaults_to_this_quarter_and_checks_status() -> None:
    fields, reason = desk_intake.clean_goal({"title": "Book 40 jobs"})
    assert reason == "" and fields["status"] == "planned" and 1 <= fields["quarter"] <= 4
    assert "Status" in desk_intake.clean_goal({"title": "x", "status": "fine"})[1]
    assert "Progress" in desk_intake.clean_goal({"title": "x", "progress": 500})[1]
