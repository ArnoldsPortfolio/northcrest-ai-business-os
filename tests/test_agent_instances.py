"""The Sales Agent is the Personal Assistant plus a sales focus, limited to leads, contacts, companies, tasks and quotes."""

from northcrest_assistant.agent_catalog import PERSONAL_KEY, SALES_WRITES, AgentCatalog
from northcrest_assistant.context import ContextBuilder
from northcrest_assistant.permissions import role_note


def test_sales_builds_on_the_personal_assistant_and_others_do_not():
    catalog = AgentCatalog()
    sales = catalog.get("sales-lead-follow-up")
    assert sales.base == PERSONAL_KEY and sales.write_tools == SALES_WRITES
    assert catalog.get(PERSONAL_KEY).base is None and catalog.get(PERSONAL_KEY).write_tools is None
    assert catalog.get("fin-invoicing").base is None


def test_sales_never_gets_money_mail_or_settings_tools():
    forbidden = {"create_invoice", "email_me", "set_revenue_goal", "update_automation_schedule", "add_vendor", "schedule_meeting", "add_goal"}
    assert not forbidden & set(SALES_WRITES)


def test_sales_instructions_carry_the_assistant_rules_then_the_sales_focus():
    builder = ContextBuilder()
    plain = builder.instructions({})
    sales = builder.for_agent("SALES FOCUS TEXT", {}, True, specialty="SALES FOCUS TEXT")
    assert plain.split("Fleet data")[0].strip() in sales
    assert "the rules above win" in sales and sales.index("SALES FOCUS TEXT") > sales.index(plain.split("\n")[0])
    assert builder.for_agent("persona only", {}, False).startswith("persona only")


def test_the_role_note_lists_only_what_the_agent_may_save():
    note = role_note("owner", SALES_WRITES)
    assert "create_quote" in note and "create_invoice" not in note.split("You may save:")[1].split(".")[0]
    assert "cannot" in note and "create invoice" in note
