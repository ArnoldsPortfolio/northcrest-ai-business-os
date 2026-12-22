"""Business email dashboard: sample inbox, cards, lists, search, and the four actions."""

import os
import uuid
from datetime import datetime, timedelta, timezone

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
TECH = "riley.brooks@summitpeak.example"


def _login(email: str) -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text
    return client


@pytest.fixture()
def mail():
    """The owner's client, with a clean sample inbox loaded and removed afterwards."""
    with psycopg.connect(MIGRATE, row_factory=dict_row, autocommit=True) as conn:
        tenant = conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()
        if tenant is None:
            pytest.skip("seed data is not loaded")

        def wipe() -> None:
            conn.execute("DELETE FROM mail_visits WHERE tenant_id = %s", (tenant["id"],))
            conn.execute("DELETE FROM mail_messages WHERE tenant_id = %s", (tenant["id"],))
            conn.execute("DELETE FROM mail_threads WHERE tenant_id = %s", (tenant["id"],))
            conn.execute("DELETE FROM mail_accounts WHERE tenant_id = %s", (tenant["id"],))

        wipe()
        client = _login(OWNER)
        assert client.post("/v1/mail/sample").status_code == 200
        yield client
        wipe()


def _subjects(client: TestClient, **query) -> list[str]:
    response = client.get("/v1/mail/threads", params=query)
    assert response.status_code == 200, response.text
    return [row["subject"] for row in response.json()["threads"]]


def _id(client: TestClient, subject: str) -> str:
    for row in client.get("/v1/mail/threads", params={"list": "all"}).json()["threads"]:
        if row["subject"] == subject:
            return row["id"]
    raise AssertionError(subject)


def test_cards_match_the_lists_behind_them(mail: TestClient) -> None:
    counts = mail.get("/v1/mail/overview").json()["counts"]
    for card, key in [("attention", "attention"), ("needs_reply", "needs_reply"), ("waiting", "waiting"), ("overdue", "overdue"), ("workload", "workload")]:
        assert counts[key] == len(_subjects(mail, list=card)), card
    assert counts["attention"] == 4
    assert counts["overdue"] == 1
    assert "Re: Spring maintenance visit" in _subjects(mail, list="overdue")


def test_every_conversation_shows_what_the_dashboard_needs(mail: TestClient) -> None:
    row = next(r for r in mail.get("/v1/mail/threads").json()["threads"] if r["subject"] == "Invoice 1042 disputed")
    assert row["contact_name"] == "Marcus Webb"
    assert row["summary"] and row["priority"] == "high" and row["priority_reason"]
    assert row["owner_name"] and row["account_label"] == "Billing"
    assert row["next_action"].startswith("Reply to Marcus Webb")


def test_priority_sort_puts_urgent_first_and_date_sort_puts_newest_first(mail: TestClient) -> None:
    assert _subjects(mail)[0] == "Water heater is leaking, need someone today"
    by_date = mail.get("/v1/mail/threads", params={"sort": "date"}).json()["threads"]
    stamps = [row["last_message_at"] for row in by_date]
    assert stamps == sorted(stamps, reverse=True)


def test_filters_combine(mail: TestClient) -> None:
    accounts = {a["label"]: a["id"] for a in mail.get("/v1/mail/overview").json()["accounts"]}
    assert _subjects(mail, account=accounts["Billing"]) == ["Invoice 1042 disputed", "Payment terms for the March contract"]
    assert _subjects(mail, category="Sales", account=accounts["Main office"]) == ["Quote for annual HVAC service"]
    assert _subjects(mail, sender="priya", status="waiting") == ["Re: Spring maintenance visit"]
    assert _subjects(mail, owner="unassigned", category="Vendors") == []


def test_one_account_failing_to_sync_is_visible(mail: TestClient) -> None:
    failed = [a for a in mail.get("/v1/mail/overview").json()["accounts"] if a["failed"]]
    assert [a["label"] for a in failed] == ["Sales line"]
    assert "Reconnect" in failed[0]["sync_error"]


def test_search_finds_bodies_senders_and_attachments_and_shows_the_match(mail: TestClient) -> None:
    body = mail.get("/v1/mail/threads", params={"q": "walk-in cooler", "list": "all"}).json()["threads"]
    assert [r["subject"] for r in body] == ["Thanks, all fixed!"]
    assert "walk-in cooler" in body[0]["match"]
    file = mail.get("/v1/mail/threads", params={"q": "quote-1042", "list": "all"}).json()["threads"]
    assert file[0]["match"] == "Attachment: quote-1042.pdf"
    assert _subjects(mail, q="marcus") == ["Invoice 1042 disputed"]
    assert _subjects(mail, q="100%") == []
    assert _subjects(mail, q="april", category="Customers") == ["Re: Spring maintenance visit"]


def test_reply_goes_out_under_the_receiving_account_and_moves_the_thread_to_waiting(mail: TestClient) -> None:
    thread = _id(mail, "Invoice 1042 disputed")
    done = mail.post(f"/v1/mail/threads/{thread}/reply", json={"body": "Corrected invoice attached."})
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["status"] == "waiting" and body["needs_reply"] is False
    sent = body["messages"][-1]
    assert sent["direction"] == "out" and sent["from_email"] == "billing@sample-company.example"
    assert sent["to_email"] == "marcus@webb-property.example"
    assert "Invoice 1042 disputed" not in _subjects(mail, list="needs_reply")
    assert mail.post(f"/v1/mail/threads/{thread}/reply", json={"body": "  "}).status_code == 400


def test_assign_snooze_resolve_and_reopen(mail: TestClient) -> None:
    thread = _id(mail, "Quote for annual HVAC service")
    me = next(m for m in mail.get("/v1/mail/overview").json()["members"] if m["role"] == "owner")
    assigned = mail.post(f"/v1/mail/threads/{thread}/assign", json={"user_id": me["id"]}).json()
    assert assigned["owner_name"] == me["full_name"]
    assert mail.post(f"/v1/mail/threads/{thread}/assign", json={"user_id": str(uuid.uuid4())}).status_code == 400
    assert mail.post(f"/v1/mail/threads/{thread}/assign", json={"user_id": None}).json()["owner_name"] is None

    soon = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    assert mail.post(f"/v1/mail/threads/{thread}/snooze", json={"until": soon}).status_code == 400
    later = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    assert mail.post(f"/v1/mail/threads/{thread}/snooze", json={"until": later}).json()["status"] == "snoozed"
    assert "Quote for annual HVAC service" not in _subjects(mail, list="needs_reply")
    assert "Quote for annual HVAC service" in _subjects(mail, list="snoozed")

    assert mail.post(f"/v1/mail/threads/{thread}/reopen").json()["status"] == "open"
    assert mail.post(f"/v1/mail/threads/{thread}/resolve").json()["status"] == "resolved"
    assert "Quote for annual HVAC service" not in _subjects(mail)
    assert "Quote for annual HVAC service" in _subjects(mail, list="resolved")


def test_snoozed_conversation_returns_by_itself_when_due(mail: TestClient) -> None:
    thread = _id(mail, "Team schedule for next week")
    assert mail.post(f"/v1/mail/threads/{thread}/snooze", json={"until": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()}).status_code == 200
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("UPDATE mail_threads SET snoozed_until = now() - interval '1 minute' WHERE id = %s", (thread,))
    assert "Team schedule for next week" in _subjects(mail, list="needs_reply")


def _sections(client: TestClient) -> dict:
    summary = client.get("/v1/mail/overview").json()["summary"]
    return {section["title"]: section["items"] for section in summary["sections"]}


def test_summary_marks_facts_and_suggestions_and_links_each_to_a_thread(mail: TestClient) -> None:
    sections = _sections(mail)
    items = [item for items in sections.values() for item in items]
    assert {item["kind"] for item in items} == {"fact", "suggestion"}
    assert all(item["thread_id"] for item in items)
    assert all(item["kind"] == "suggestion" for item in sections["Suggested for today"])
    assert all(item["kind"] == "fact" for title, found in sections.items() if title != "Suggested for today" for item in found)
    assert "Overdue replies and follow-ups" in sections and "Important new conversations" in sections


def test_sample_loads_once_and_others_are_kept_out(mail: TestClient) -> None:
    assert mail.post("/v1/mail/sample").status_code == 400
    tech = _login(TECH)
    assert tech.get("/v1/mail/overview").status_code == 403
    assert TestClient(app).get("/v1/mail/overview").status_code in (401, 403)


def test_a_bad_id_is_not_found(mail: TestClient) -> None:
    assert mail.get("/v1/mail/threads/not-an-id").status_code == 404
    assert mail.get(f"/v1/mail/threads/{uuid.uuid4()}").status_code == 404


def _post(client: TestClient, thread: str, action: str, **body):
    response = client.post(f"/v1/mail/threads/{thread}/{action}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_a_priority_you_pick_beats_the_rules_until_you_hand_it_back(mail: TestClient) -> None:
    thread = _id(mail, "Team schedule for next week")
    assert _post(mail, thread, "priority", priority="urgent")["priority_reason"] == "Set by you."
    reply = _post(mail, thread, "simulate-reply", body="Thanks, sounds good.")
    assert reply["priority"] == "urgent" and reply["priority_manual"] is True
    handed_back = _post(mail, thread, "priority", priority=None)
    assert handed_back["priority_manual"] is False and handed_back["priority"] == "normal"
    assert handed_back["priority_reason"].startswith("Suggested:")
    assert mail.post(f"/v1/mail/threads/{thread}/priority", json={"priority": "loud"}).status_code == 400


def test_automatic_priority_gives_a_reason_for_deadlines_and_requests(mail: TestClient) -> None:
    rows = {r["subject"]: r for r in mail.get("/v1/mail/threads", params={"list": "all"}).json()["threads"]}
    thread = rows["Team schedule for next week"]["id"]
    reply = _post(mail, thread, "simulate-reply", body="Can you send the quote by Friday? It is urgent.")
    assert reply["priority"] in ("high", "urgent")
    assert "deadline" in reply["priority_reason"] and "asks for something" in reply["priority_reason"]


def test_marking_a_contact_important_raises_their_open_conversations(mail: TestClient) -> None:
    thread = _id(mail, "Delivery moved to Thursday")
    before = mail.get(f"/v1/mail/threads/{thread}").json()
    assert before["contact_important"] is False
    assert mail.post("/v1/mail/contacts/important", json={"email": "orders@greenline-supply.example", "important": True}).json()["rechecked"] == 1
    after = mail.get(f"/v1/mail/threads/{thread}").json()
    assert after["contact_important"] is True
    assert after["priority"] in ("high", "urgent") and "marked important" in after["priority_reason"]
    mail.post("/v1/mail/contacts/important", json={"email": "orders@greenline-supply.example", "important": False})
    assert mail.get(f"/v1/mail/threads/{thread}").json()["contact_important"] is False


def test_you_can_add_and_remove_a_conversation_from_needs_reply(mail: TestClient) -> None:
    thread = _id(mail, "Team schedule for next week")
    assert "Team schedule for next week" in _subjects(mail, list="needs_reply")
    assert _post(mail, thread, "needs-reply", needs_reply=False)["needs_reply"] is False
    assert "Team schedule for next week" not in _subjects(mail, list="needs_reply")
    done = _post(mail, _id(mail, "Delivery moved to Thursday"), "needs-reply", needs_reply=True)
    assert done["needs_reply"] is True and "Delivery moved to Thursday" in _subjects(mail, list="needs_reply")


def test_reply_can_set_a_follow_up_and_it_comes_due(mail: TestClient) -> None:
    thread = _id(mail, "Quote for annual HVAC service")
    sent = mail.post(f"/v1/mail/threads/{thread}/reply", json={"body": "Quote attached.", "follow_up_days": 3}).json()
    assert sent["status"] == "waiting"
    due = datetime.fromisoformat(sent["follow_up_at"])
    assert timedelta(days=2, hours=23) < due - datetime.now(timezone.utc) < timedelta(days=3, hours=1)
    assert mail.post(f"/v1/mail/threads/{thread}/reply", json={"body": "again", "follow_up_days": 400}).status_code == 400
    assert "Quote for annual HVAC service" not in _subjects(mail, list="overdue")
    past = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    assert _post(mail, thread, "follow-up", at=past)["overdue"] is True
    assert "Quote for annual HVAC service" in _subjects(mail, list="overdue")
    assert _post(mail, thread, "follow-up", at=None)["follow_up_at"] is None
    assert "Quote for annual HVAC service" not in _subjects(mail, list="overdue")


def test_a_suggested_follow_up_draft_is_ready_to_edit(mail: TestClient) -> None:
    thread = mail.get(f"/v1/mail/threads/{_id(mail, 'Re: Spring maintenance visit')}").json()
    assert thread["follow_up_draft"].startswith("Hi Priya,")
    assert "Re: Spring maintenance visit" in thread["follow_up_draft"]
    assert "Jordan Hale" in thread["follow_up_draft"]


def test_an_answer_clears_waiting_and_stops_the_reminder(mail: TestClient) -> None:
    thread = _id(mail, "Re: Spring maintenance visit")
    assert "Re: Spring maintenance visit" in _subjects(mail, list="overdue")
    answered = _post(mail, thread, "simulate-reply", body="April 11 works. Can you confirm a time?")
    assert answered["status"] == "open" and answered["needs_reply"] is True and answered["follow_up_at"] is None
    assert "Re: Spring maintenance visit" not in _subjects(mail, list="overdue")
    assert "Re: Spring maintenance visit" not in _subjects(mail, list="waiting")


def test_resolving_stops_the_reminder(mail: TestClient) -> None:
    thread = _id(mail, "Re: Spring maintenance visit")
    assert _post(mail, thread, "resolve")["follow_up_at"] is None
    past = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    assert mail.post(f"/v1/mail/threads/{thread}/follow-up", json={"at": past}).status_code == 400


def test_a_new_request_reopens_resolved_work_but_a_thank_you_does_not(mail: TestClient) -> None:
    thread = _id(mail, "Thanks, all fixed!")
    assert _post(mail, thread, "simulate-reply", body="Thanks again!")["status"] == "resolved"
    reopened = _post(mail, thread, "simulate-reply", body="Actually the cooler stopped again. Can someone come today?")
    assert reopened["status"] == "open" and reopened["needs_reply"] is True
    assert reopened["priority"] in ("high", "urgent")


def test_an_incoming_message_surfaces_a_snoozed_conversation_early(mail: TestClient) -> None:
    thread = _id(mail, "Quote for annual HVAC service")
    later = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    assert _post(mail, thread, "snooze", until=later)["status"] == "snoozed"
    assert _post(mail, thread, "simulate-reply", body="Any update on the quote?")["status"] == "open"


def test_simulated_replies_are_refused_on_real_accounts(mail: TestClient) -> None:
    thread = _id(mail, "Invoice 1042 disputed")
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("UPDATE mail_accounts SET provider = 'gmail' WHERE address = 'billing@sample-company.example'")
    assert mail.post(f"/v1/mail/threads/{thread}/simulate-reply", json={"body": "hi"}).status_code == 400


CASEY = "casey.nguyen@summitpeak.example"


def test_internal_notes_stay_apart_from_messages_and_show_who_wrote_them(mail: TestClient) -> None:
    thread = _id(mail, "Invoice 1042 disputed")
    done = _post(mail, thread, "notes", body="Marcus is right, waive the trip charge.")
    assert done["notes"][-1]["body"].startswith("Marcus is right") and done["notes"][-1]["author"] == "Jordan Hale"
    assert all("waive the trip charge" not in message["body"] for message in done["messages"])
    assert mail.post(f"/v1/mail/threads/{thread}/notes", json={"body": "  "}).status_code == 400
    assert mail.post(f"/v1/mail/threads/{thread}/notes", json={"body": "x" * 4001}).status_code == 400


def test_the_team_sees_the_same_owner_notes_and_history(mail: TestClient) -> None:
    thread = _id(mail, "Quote for annual HVAC service")
    me = next(m for m in mail.get("/v1/mail/overview").json()["members"] if m["role"] == "owner")
    _post(mail, thread, "assign", user_id=me["id"])
    _post(mail, thread, "notes", body="I will quote this one.")
    colleague = _login(CASEY)
    seen = colleague.get(f"/v1/mail/threads/{thread}").json()
    assert seen["owner_name"] == "Jordan Hale"
    assert [note["body"] for note in seen["notes"]] == ["I will quote this one."]
    mine = colleague.get("/v1/mail/threads", params={"owner": me["id"], "list": "all"}).json()["threads"]
    assert "Quote for annual HVAC service" in [row["subject"] for row in mine]


def test_history_records_who_changed_what(mail: TestClient) -> None:
    thread = _id(mail, "Team schedule for next week")
    me = next(m for m in mail.get("/v1/mail/overview").json()["members"] if m["role"] == "owner")
    _post(mail, thread, "assign", user_id=me["id"])
    _post(mail, thread, "assign", user_id=None)
    _post(mail, thread, "priority", priority="urgent")
    _post(mail, thread, "resolve")
    _post(mail, thread, "reopen")
    _post(mail, thread, "reply", body="Confirmed.")
    after = _post(mail, thread, "simulate-reply", body="Great, can you confirm the time?")
    events = [(e["kind"], e["detail"], e["actor"]) for e in after["events"]]
    assert events[0] == ("assigned", "Assigned to Jordan Hale", "Jordan Hale")
    assert ("assigned", "Unassigned", "Jordan Hale") in events
    assert ("priority", "Priority set to urgent", "Jordan Hale") in events
    assert ("status", "Marked resolved", "Jordan Hale") in events
    assert ("status", "Reopened", "Jordan Hale") in events
    assert ("message", "Replied. Waiting on the contact", "Jordan Hale") in events
    assert events[-1][0] == "message" and events[-1][1].startswith("New message from the contact") and events[-1][2] is None


def _set_visit(since_hours_ago: float, active_minutes_ago: float) -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute(
            "UPDATE mail_visits SET since_at = now() - make_interval(secs => %s), last_active_at = now() - make_interval(secs => %s)",
            (since_hours_ago * 3600, active_minutes_ago * 60),
        )


def test_summary_covers_the_time_since_the_last_visit_and_a_refresh_keeps_it(mail: TestClient) -> None:
    first = mail.get("/v1/mail/overview").json()["summary"]["since"]
    assert mail.get("/v1/mail/overview").json()["summary"]["since"] == first
    _set_visit(since_hours_ago=2, active_minutes_ago=90)
    returned = datetime.fromisoformat(mail.get("/v1/mail/overview").json()["summary"]["since"])
    assert timedelta(minutes=85) < datetime.now(timezone.utc) - returned < timedelta(minutes=95)


def test_new_important_conversations_only_include_mail_since_the_last_visit(mail: TestClient) -> None:
    mail.get("/v1/mail/overview")
    _set_visit(since_hours_ago=-1, active_minutes_ago=1)
    assert "Important new conversations" not in _sections(mail)
    _set_visit(since_hours_ago=72, active_minutes_ago=1)
    found = [item["text"] for item in _sections(mail)["Important new conversations"]]
    assert any("Water heater is leaking" in text for text in found)


def test_approval_requests_get_their_own_section(mail: TestClient) -> None:
    thread = _id(mail, "Quote for annual HVAC service")
    _post(mail, thread, "simulate-reply", body="Please approve the revised quote so we can start.")
    items = _sections(mail)["Decisions waiting for approval"]
    assert [item["thread_id"] for item in items] == [thread]
    assert "asking for approval" in items[0]["text"]


def test_team_section_shows_work_owned_by_someone_else_that_has_waited() -> None:
    owner = _login(OWNER)
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM mail_visits")
    owner.post("/v1/mail/sample")
    colleague = _login(CASEY)
    try:
        team = _sections(colleague)["Team activity needing attention"]
        assert any("Jordan Hale owns this" in item["text"] and "Invoice 1042" in item["text"] for item in team)
    finally:
        with psycopg.connect(MIGRATE, autocommit=True) as conn:
            for table in ("mail_visits", "mail_messages", "mail_threads", "mail_accounts"):
                conn.execute(f"DELETE FROM {table}")


def test_categories_are_suggested_shown_filterable_and_correctable(mail: TestClient) -> None:
    thread = _id(mail, "Invoice 1042 disputed")
    done = _post(mail, thread, "simulate-reply", body="Thanks, the refund request is on the invoice.")
    assert done["category"] == "Billing" and done["category_manual"] is False
    internal = _post(mail, _id(mail, "Team schedule for next week"), "simulate-reply", body="Can everyone confirm?")
    assert internal["category"] == "Internal operations"
    assert "Invoice 1042 disputed" in _subjects(mail, category="Billing", list="all")
    picked = _post(mail, thread, "category", category="vendors")
    assert picked["category"] == "Vendors" and picked["category_manual"] is True
    held = _post(mail, thread, "simulate-reply", body="Here is the invoice and payment again.")
    assert held["category"] == "Vendors"
    back = _post(mail, thread, "category", category=None)
    assert back["category"] == "Billing" and back["category_manual"] is False
    assert mail.post(f"/v1/mail/threads/{thread}/category", json={"category": "Made up"}).status_code == 400


def test_you_can_add_your_own_category_and_use_it(mail: TestClient) -> None:
    names = mail.post("/v1/mail/categories", json={"name": "  Warranty   claims "}).json()["categories"]
    assert "Warranty claims" in names and names[:6] == ["Customers", "Vendors", "Billing", "Sales", "Internal operations", "General correspondence"]
    assert mail.post("/v1/mail/categories", json={"name": "warranty claims"}).json()["categories"] == names
    assert "Warranty claims" in mail.get("/v1/mail/overview").json()["categories"]
    thread = _id(mail, "Delivery moved to Thursday")
    assert _post(mail, thread, "category", category="Warranty claims")["category"] == "Warranty claims"
    assert _subjects(mail, category="Warranty claims", list="all") == ["Delivery moved to Thursday"]
    assert mail.post("/v1/mail/categories", json={"name": "x" * 41}).status_code == 400


def test_quick_replies_can_be_saved_replaced_and_deleted(mail: TestClient) -> None:
    starters = mail.get("/v1/mail/templates").json()["templates"]
    assert {t["name"] for t in starters} >= {"Got it, looking into it", "Can we schedule a visit?"}
    saved = mail.post("/v1/mail/templates", json={"name": "Thanks for waiting", "body": "Hi {{first_name}}, thanks for waiting."}).json()["templates"]
    mine = next(t for t in saved if t["name"] == "Thanks for waiting")
    changed = mail.post("/v1/mail/templates", json={"name": "thanks for waiting", "body": "Updated."}).json()["templates"]
    assert [t["body"] for t in changed if t["name"].lower() == "thanks for waiting"] == ["Updated."]
    assert mail.post("/v1/mail/templates", json={"name": "", "body": "x"}).status_code == 400
    assert mail.post("/v1/mail/templates", json={"name": "Long", "body": "x" * 4001}).status_code == 400
    left = mail.delete(f"/v1/mail/templates/{mine['id']}").json()["templates"]
    assert all(t["name"].lower() != "thanks for waiting" for t in left)
    assert mail.delete(f"/v1/mail/templates/{mine['id']}").status_code == 404


def test_a_suggested_reply_is_a_draft_that_is_never_sent(mail: TestClient) -> None:
    thread = _id(mail, "Water heater is leaking, need someone today")
    body = mail.get(f"/v1/mail/threads/{thread}").json()
    assert body["reply_draft"].startswith("Hi Priya,") and "urgent" in body["reply_draft"]
    assert [m["direction"] for m in body["messages"]] == ["in"]


def test_tasks_are_suggested_with_their_source_and_need_confirming(mail: TestClient) -> None:
    thread = mail.get(f"/v1/mail/threads/{_id(mail, 'Invoice 1042 disputed')}").json()
    suggested = [task for task in thread["tasks"] if task["status"] == "suggested"]
    assert suggested and "corrected invoice" in suggested[0]["title"].lower()
    assert "Please send a corrected invoice" in suggested[0]["source_text"]
    assert suggested[0]["due_at"] is not None
    assert mail.get("/v1/mail/tasks").json()["tasks"] == []


def test_confirming_lets_you_edit_the_wording_date_and_owner_and_links_it_to_the_conversation(mail: TestClient) -> None:
    thread = _id(mail, "Invoice 1042 disputed")
    task = next(t for t in mail.get(f"/v1/mail/threads/{thread}").json()["tasks"] if t["status"] == "suggested")
    me = next(m for m in mail.get("/v1/mail/overview").json()["members"] if m["role"] == "owner")
    due = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    done = mail.post(f"/v1/mail/tasks/{task['id']}/confirm", json={"title": "Send Marcus the corrected invoice", "due_at": due, "owner_id": me["id"]})
    assert done.status_code == 200, done.text
    confirmed = next(t for t in done.json()["tasks"] if t["id"] == task["id"])
    assert confirmed["status"] == "open" and confirmed["title"] == "Send Marcus the corrected invoice" and confirmed["owner_name"] == "Jordan Hale"
    listed = mail.get("/v1/mail/tasks").json()["tasks"]
    assert [(t["subject"], t["thread_id"]) for t in listed] == [("Invoice 1042 disputed", thread)]
    finished = mail.post(f"/v1/mail/tasks/{task['id']}/complete").json()
    assert next(t for t in finished["tasks"] if t["id"] == task["id"])["status"] == "done"
    assert mail.get("/v1/mail/tasks").json()["tasks"] == []


def test_dismissed_suggestions_go_away_and_cannot_be_completed_unconfirmed(mail: TestClient) -> None:
    thread = _id(mail, "Quote for annual HVAC service")
    task = next(t for t in mail.get(f"/v1/mail/threads/{thread}").json()["tasks"] if t["status"] == "suggested")
    assert mail.post(f"/v1/mail/tasks/{task['id']}/complete").status_code == 400
    after = mail.post(f"/v1/mail/tasks/{task['id']}/dismiss").json()
    assert all(t["id"] != task["id"] for t in after["tasks"])
    assert mail.post(f"/v1/mail/tasks/{uuid.uuid4()}/dismiss").status_code == 404
    assert mail.post(f"/v1/mail/tasks/{task['id']}/confirm", json={"title": "x"}).status_code == 400


def test_new_requests_in_mail_add_suggestions_without_repeating_them(mail: TestClient) -> None:
    thread = _id(mail, "Delivery moved to Thursday")
    text = "Could you confirm Thursday morning works? We need the invoice by tomorrow."
    first = _post(mail, thread, "simulate-reply", body=text)
    titles = sorted(t["title"] for t in first["tasks"])
    assert titles == ["Could you confirm Thursday morning works", "We need the invoice by tomorrow"]
    dated = next(t for t in first["tasks"] if t["title"].startswith("We need"))
    assert dated["due_at"] is not None and next(t for t in first["tasks"] if t["title"].startswith("Could")).get("due_at") is None
    again = _post(mail, thread, "simulate-reply", body=text)
    assert len(again["tasks"]) == 2


def test_you_can_add_a_task_by_hand(mail: TestClient) -> None:
    thread = _id(mail, "Delivery moved to Thursday")
    done = _post(mail, thread, "tasks", title="Move the install crew to Thursday", due_at=None, owner_id=None)
    assert [t["status"] for t in done["tasks"]] == ["open"]
    assert mail.post(f"/v1/mail/threads/{thread}/tasks", json={"title": " "}).status_code == 400


def test_a_custom_snooze_time_works_and_can_be_cancelled(mail: TestClient) -> None:
    thread = _id(mail, "Quote for annual HVAC service")
    when = (datetime.now(timezone.utc) + timedelta(days=3, hours=2)).isoformat()
    snoozed = _post(mail, thread, "snooze", until=when)
    assert snoozed["status"] == "snoozed" and snoozed["snoozed_until"].startswith(when[:13])
    assert thread not in [r["id"] for r in mail.get("/v1/mail/threads").json()["threads"]]
    assert _post(mail, thread, "reopen")["status"] == "open"


# --- analytics ---


@pytest.fixture()
def counted():
    """A tiny inbox with known timings, so every analytics number can be checked by hand."""
    with psycopg.connect(MIGRATE, row_factory=dict_row, autocommit=True) as conn:
        tenant = conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()
        if tenant is None:
            pytest.skip("seed data is not loaded")
        tid = tenant["id"]
        for table in ("mail_visits", "mail_messages", "mail_threads", "mail_accounts"):
            conn.execute(f"DELETE FROM {table} WHERE tenant_id = %s", (tid,))
        people = {r["full_name"]: r["id"] for r in conn.execute("SELECT id, full_name FROM users WHERE tenant_id = %s", (tid,)).fetchall()}
        account = conn.execute(
            "INSERT INTO mail_accounts (tenant_id, label, address) VALUES (%s, 'Main', 'office@counted.example') RETURNING id", (tid,)
        ).fetchone()["id"]

        def make(subject, hours_ago, reply_minutes, status, needs_reply, owner=None, overdue=False):
            thread = conn.execute(
                """
                INSERT INTO mail_threads (tenant_id, account_id, subject, contact_email, status, needs_reply, owner_id, follow_up_at, last_message_at)
                VALUES (%s, %s, %s, 'who@customer.example', %s, %s, %s, %s, now() - make_interval(hours => %s)) RETURNING id
                """,
                (tid, account, subject, status, needs_reply, people.get(owner), "2020-01-01" if overdue else None, hours_ago),
            ).fetchone()["id"]
            conn.execute(
                "INSERT INTO mail_messages (tenant_id, thread_id, direction, from_email, to_email, body, sent_at) "
                "VALUES (%s, %s, 'in', 'who@customer.example', 'office@counted.example', 'Hello', now() - make_interval(hours => %s))",
                (tid, thread, hours_ago),
            )
            if reply_minutes is not None:
                conn.execute(
                    "INSERT INTO mail_messages (tenant_id, thread_id, direction, from_email, to_email, body, sent_at) "
                    "VALUES (%s, %s, 'out', 'office@counted.example', 'who@customer.example', 'Hi', "
                    "now() - make_interval(hours => %s) + make_interval(mins => %s))",
                    (tid, thread, hours_ago, reply_minutes),
                )
            return str(thread)

        ids = {
            "A": make("A fast reply", 2, 30, "waiting", False, "Jordan Hale", overdue=True),
            "B": make("B slow reply", 5, 90, "waiting", False, "Casey Nguyen"),
            "C": make("C older reply", 72, 60, "resolved", False),
            "D": make("D unanswered", 1, None, "open", True),
            "E": make("E long ago", 40 * 24, 20, "resolved", False),
            "F": make("F resolved unanswered", 4, None, "resolved", False),
        }
        yield _login(OWNER), ids
        for table in ("mail_messages", "mail_threads", "mail_accounts"):
            conn.execute(f"DELETE FROM {table} WHERE tenant_id = %s", (tid,))


def test_analytics_numbers_match_the_inbox_and_each_has_a_definition(counted) -> None:
    client, _ = counted
    report = client.get("/v1/mail/analytics").json()
    assert report["range"]["days"] == 30
    assert report["first_response"] | {"definition": ""} == {"answered": 3, "average_minutes": 60.0, "median_minutes": 60.0, "definition": ""}
    assert report["unanswered"]["count"] == 1
    assert report["overdue"]["count"] == 1
    owners = {row["owner_name"]: row["count"] for row in report["open_by_owner"]["rows"]}
    assert owners == {"Jordan Hale": 1, "Casey Nguyen": 1, "Unassigned": 1} and report["open_by_owner"]["total"] == 3
    assert report["volume"]["total"] == 5 and len(report["volume"]["by_day"]) == 30
    assert sum(day["count"] for day in report["volume"]["by_day"]) == 5
    for key in ("first_response", "unanswered", "overdue", "open_by_owner", "volume"):
        assert len(report[key]["definition"]) > 30, key


def test_a_wider_range_includes_older_conversations(counted) -> None:
    client, _ = counted
    since = (datetime.now(timezone.utc) - timedelta(days=60)).date().isoformat()
    report = client.get("/v1/mail/analytics", params={"since": since}).json()
    assert report["volume"]["total"] == 6 and report["first_response"]["answered"] == 4
    assert report["first_response"]["median_minutes"] == 45.0


def test_an_empty_range_has_no_response_times_instead_of_zero(counted) -> None:
    client, _ = counted
    far = (datetime.now(timezone.utc) - timedelta(days=200)).date().isoformat()
    report = client.get("/v1/mail/analytics", params={"since": far, "until": far}).json()
    assert report["first_response"]["average_minutes"] is None and report["first_response"]["answered"] == 0
    assert report["volume"]["total"] == 0 and len(report["volume"]["by_day"]) == 1


def _behind(client: TestClient, metric: str, **query):
    response = client.get("/v1/mail/analytics/conversations", params={"metric": metric, **query})
    assert response.status_code == 200, response.text
    return response.json()["threads"]


def test_every_metric_opens_the_conversations_behind_it(counted) -> None:
    client, ids = counted
    assert [t["subject"] for t in _behind(client, "unanswered")] == ["D unanswered"]
    assert [t["subject"] for t in _behind(client, "overdue")] == ["A fast reply"]
    slow_first = _behind(client, "first_response")
    assert [(t["subject"], t["response_minutes"]) for t in slow_first] == [("B slow reply", 90.0), ("C older reply", 60.0), ("A fast reply", 30.0)]
    assert [t["subject"] for t in _behind(client, "open", owner="unassigned")] == ["D unanswered"]
    assert sorted(t["subject"] for t in _behind(client, "open")) == ["A fast reply", "B slow reply", "D unanswered"]
    assert {t["id"] for t in _behind(client, "volume")} == {ids[k] for k in "ABCDF"}
    assert all(t["next_action"] for t in _behind(client, "volume"))


def test_volume_can_be_opened_for_one_day(counted) -> None:
    from zoneinfo import ZoneInfo

    client, _ = counted
    # D is one hour old, so just after midnight in Los Angeles it belongs to the previous local day.
    day_key = (datetime.now(timezone.utc) - timedelta(hours=1)).astimezone(ZoneInfo("America/Los_Angeles")).date().isoformat()
    day = {t["subject"] for t in _behind(client, "volume", day=day_key)}
    assert "D unanswered" in day and "C older reply" not in day


def test_analytics_rejects_bad_ranges_and_other_roles(counted) -> None:
    client, _ = counted
    assert client.get("/v1/mail/analytics", params={"since": "2026-12-20", "until": "2026-12-01"}).status_code == 400
    assert client.get("/v1/mail/analytics", params={"since": "2020-01-01", "until": "2026-12-01"}).status_code == 400
    assert client.get("/v1/mail/analytics", params={"since": "soon"}).status_code == 400
    assert client.get("/v1/mail/analytics/conversations", params={"metric": "nope"}).status_code == 400
    assert _login(TECH).get("/v1/mail/analytics").status_code == 403


def test_the_platform_admin_can_open_email_and_a_technician_is_told_why_not() -> None:
    from northcrest_db.platform_admin import PlatformAdminAccount

    admin = TestClient(app)
    response = admin.post("/v1/session/login", json={"email": PlatformAdminAccount.EMAIL, "password": StaffLogin().password_for(PlatformAdminAccount.EMAIL)})
    assert response.status_code == 200, response.text
    assert admin.get("/v1/mail/overview").status_code == 200
    refused = _login(TECH).get("/v1/mail/overview")
    assert refused.status_code == 403
    assert "technician" in refused.json()["detail"]
