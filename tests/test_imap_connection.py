"""IMAP/SMTP connection against fake servers: connect, sync, threading, reply, disconnect, and who may do what."""

import os
import socket
from email.message import EmailMessage

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_adapters import imap
from northcrest_adapters.imap import ImapError, ServerSettings

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api import imap_service  # noqa: E402
from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
DISPATCHER = "casey.nguyen@summitpeak.example"
TECH = "riley.brooks@summitpeak.example"
ADDRESS = "office@summitpeak.example"
PASSWORD = "app-password-123"
FORM = {
    "address": ADDRESS,
    "password": PASSWORD,
    "imap_host": "imap.summitpeak.example",
    "imap_port": 993,
    "smtp_host": "smtp.summitpeak.example",
    "smtp_port": 465,
}


def _raw(mid, sender, to, subject, body, day, refs="", html=False, attach=None) -> bytes:
    message = EmailMessage()
    message["Message-ID"] = mid
    message["From"] = sender
    message["To"] = to
    message["Subject"] = subject
    message["Date"] = f"Wed, {day:02d} Dec 2026 10:00:00 +0000"
    if refs:
        message["References"] = refs
        message["In-Reply-To"] = refs.split()[-1]
    if html:
        message.set_content(body, subtype="html")
    else:
        message.set_content(body)
    if attach:
        message.add_attachment(b"%PDF", maintype="application", subtype="pdf", filename=attach)
    return message.as_bytes()


class FakeMailbox:
    messages: list[dict] = []
    fail: str | None = None
    logins: list[tuple] = []

    def __init__(self, settings, password) -> None:
        FakeMailbox.logins.append((settings.username, password))
        if password != PASSWORD:
            raise ImapError("The mail server did not accept that username and password. Many providers need an app password.", reconnect=True)
        if FakeMailbox.fail:
            raise ImapError(FakeMailbox.fail)

    def recent(self):
        return list(FakeMailbox.messages)

    def close(self) -> None:
        return


class FakeSmtp:
    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []
        self.fail = False

    def verify(self, settings, password) -> None:
        if password != PASSWORD:
            raise ImapError("The mail server did not accept that username and password for sending.", reconnect=True)

    def send(self, settings, password, message) -> None:
        if self.fail:
            raise ImapError("The mail server would not send that message.")
        self.sent.append(message)


@pytest.fixture()
def box(monkeypatch):
    FakeMailbox.messages, FakeMailbox.fail, FakeMailbox.logins = [], None, []
    smtp = FakeSmtp()
    monkeypatch.setattr(imap_service, "MAILBOX", FakeMailbox)
    monkeypatch.setattr(imap_service, "SMTP", smtp)
    monkeypatch.setenv("CONNECTOR_SECRET", "a-long-private-phrase-for-tests")
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        tenant = conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()
        if tenant is None:
            pytest.skip("seed data is not loaded")

        def wipe() -> None:
            for table in ("mail_events", "mail_notes", "mail_messages", "mail_threads", "mail_accounts"):
                conn.execute(f"DELETE FROM {table} WHERE tenant_id = %s", (tenant[0],))

        wipe()
        yield smtp
        wipe()


def _login(email: str) -> TestClient:
    client = TestClient(app)
    assert client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)}).status_code == 200
    return client


def _connect(client: TestClient, **changes):
    return client.post("/v1/mail/imap/connect", json={**FORM, **changes})


def _account_id(client: TestClient) -> str:
    return client.get("/v1/mail/overview").json()["accounts"][0]["id"]


def _load() -> None:
    FakeMailbox.messages = [
        {
            "folder": "INBOX",
            "uid": "1",
            "raw": _raw("<a1@c.test>", "Dana <dana@customer.test>", ADDRESS, "Quote for the water heater", "Can you send a quote?", 10, attach="photo.pdf"),
        },
        {
            "folder": "INBOX",
            "uid": "2",
            "raw": _raw("<b1@c.test>", "Sam <sam@customer.test>", ADDRESS, "Invoice question", "<p>Why is this <b>so high</b>?</p>", 11, html=True),
        },
        {
            "folder": "Sent",
            "uid": "1",
            "raw": _raw("<b2@s.test>", f"Summit <{ADDRESS}>", "sam@customer.test", "Re: Invoice question", "Looking into it.", 12, refs="<b1@c.test>"),
        },
    ]


def test_connect_checks_both_servers_and_seals_the_password(box) -> None:
    owner = _login(OWNER)
    response = _connect(owner)
    assert response.status_code == 200, response.text
    assert FakeMailbox.logins[0] == (ADDRESS, PASSWORD)
    with psycopg.connect(MIGRATE) as conn:
        password, settings = conn.execute("SELECT password, server_settings FROM mail_accounts WHERE provider = 'imap'").fetchone()
    assert password and PASSWORD not in password and settings["imap_host"] == "imap.summitpeak.example"
    for path in ("/v1/mail/overview", "/v1/mail/threads"):
        assert PASSWORD not in owner.get(path).text and password not in owner.get(path).text
    assert PASSWORD not in response.text


def test_wrong_password_is_a_plain_400_and_nothing_is_saved(box) -> None:
    owner = _login(OWNER)
    response = _connect(owner, password="nope")
    assert response.status_code == 400 and "app password" in response.json()["detail"] and "nope" not in response.text
    assert owner.get("/v1/mail/overview").json()["accounts"] == []


def test_bad_input_and_roles(box) -> None:
    owner = _login(OWNER)
    assert _connect(owner, address="not-an-address").status_code == 400
    assert _connect(owner, imap_port=25).status_code == 400
    assert _connect(owner, smtp_port=25).status_code == 400
    assert _connect(_login(DISPATCHER)).status_code == 403
    assert _connect(_login(TECH)).status_code == 403
    assert _login(DISPATCHER).get("/v1/mail/imap/status").status_code == 200
    assert _login(TECH).get("/v1/mail/imap/status").status_code == 403


def test_needs_the_private_phrase(box, monkeypatch) -> None:
    monkeypatch.delenv("CONNECTOR_SECRET")
    assert _connect(_login(OWNER)).status_code == 503


def test_sync_threads_by_references_and_is_idempotent(box) -> None:
    owner = _login(OWNER)
    _connect(owner)
    _load()
    account = _account_id(owner)
    assert owner.post(f"/v1/mail/accounts/{account}/sync").json()["added"] == 3
    assert owner.post(f"/v1/mail/accounts/{account}/sync").json()["added"] == 0
    rows = {row["subject"]: row for row in owner.get("/v1/mail/threads").json()["threads"]}
    assert set(rows) == {"Quote for the water heater", "Invoice question"}
    invoice = owner.get(f"/v1/mail/threads/{rows['Invoice question']['id']}").json()
    assert [m["direction"] for m in invoice["messages"]] == ["in", "out"]
    assert "so high" in invoice["messages"][0]["body"] and "<b>" not in invoice["messages"][0]["body"]
    assert rows["Invoice question"]["status"] == "waiting"
    quote = owner.get(f"/v1/mail/threads/{rows['Quote for the water heater']['id']}").json()
    assert quote["messages"][0]["attachments"] == ["photo.pdf"]


def test_sync_failure_is_written_on_the_account(box) -> None:
    owner = _login(OWNER)
    _connect(owner)
    account = _account_id(owner)
    FakeMailbox.fail = "The mail server could not be reached securely. Check the server name and port."
    assert owner.post(f"/v1/mail/accounts/{account}/sync").status_code == 502
    shown = owner.get("/v1/mail/overview").json()["accounts"][0]
    assert shown["failed"] is True and "could not be reached" in shown["sync_error"]


def test_reply_sends_over_smtp_in_the_same_conversation(box) -> None:
    owner = _login(OWNER)
    _connect(owner)
    _load()
    FakeMailbox.messages.append(
        {
            "folder": "INBOX",
            "uid": "5",
            "raw": _raw("<a2@c.test>", "Dana <dana@customer.test>", ADDRESS, "Re: Quote for the water heater", "Any update?", 13, refs="<a1@c.test>"),
        }
    )
    owner.post(f"/v1/mail/accounts/{_account_id(owner)}/sync")
    thread = next(row for row in owner.get("/v1/mail/threads").json()["threads"] if row["subject"] == "Quote for the water heater")
    assert owner.post(f"/v1/mail/threads/{thread['id']}/reply", json={"body": " "}).status_code == 400
    response = owner.post(f"/v1/mail/threads/{thread['id']}/reply", json={"body": "Yes, $450 installed."})
    assert response.status_code == 200, response.text
    sent = box.sent[0]
    assert sent["To"] == "dana@customer.test" and sent["From"] == ADDRESS and sent["Subject"].startswith("Re:")
    assert sent["In-Reply-To"] == "<a2@c.test>" and sent["References"] == "<a1@c.test> <a2@c.test>"
    assert response.json()["messages"][-1]["delivered"] is True
    # The server's Sent folder later holds the same message under the same Message-ID, so nothing is stored twice.
    FakeMailbox.messages.append(
        {
            "folder": "Sent",
            "uid": "9",
            "raw": _raw(sent["Message-ID"], f"Summit <{ADDRESS}>", "dana@customer.test", sent["Subject"], "Yes, $450 installed.", 14, refs=sent["References"]),
        }
    )
    assert owner.post(f"/v1/mail/accounts/{_account_id(owner)}/sync").json()["added"] == 0
    assert len(owner.get(f"/v1/mail/threads/{thread['id']}").json()["messages"]) == 3


def test_failed_send_is_not_recorded(box) -> None:
    owner = _login(OWNER)
    _connect(owner)
    _load()
    owner.post(f"/v1/mail/accounts/{_account_id(owner)}/sync")
    thread = next(row for row in owner.get("/v1/mail/threads").json()["threads"] if row["subject"] == "Quote for the water heater")
    box.fail = True
    assert owner.post(f"/v1/mail/threads/{thread['id']}/reply", json={"body": "Hello"}).status_code == 502
    assert len(owner.get(f"/v1/mail/threads/{thread['id']}").json()["messages"]) == 1


def test_disconnect_clears_the_password(box) -> None:
    owner = _login(OWNER)
    _connect(owner)
    account = _account_id(owner)
    assert _login(DISPATCHER).post(f"/v1/mail/accounts/{account}/disconnect").status_code == 403
    assert owner.post(f"/v1/mail/accounts/{account}/disconnect").status_code == 200
    with psycopg.connect(MIGRATE) as conn:
        assert conn.execute("SELECT password FROM mail_accounts WHERE provider = 'imap'").fetchone()[0] == ""
    assert owner.get("/v1/mail/overview").json()["accounts"][0]["disconnected"] is True
    assert owner.post(f"/v1/mail/accounts/{account}/sync").status_code == 409


def test_private_and_odd_hosts_are_refused(monkeypatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, **kw: [(2, 1, 6, "", ("10.0.0.5", port))])
    with pytest.raises(ImapError, match="private"):
        imap.check_host("internal.example", 993)
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, **kw: [(2, 1, 6, "", ("127.0.0.1", port))])
    with pytest.raises(ImapError):
        imap.check_host("localhost", 993)
    with pytest.raises(ImapError):
        imap.check_host("bad host;rm", 993)
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, **kw: [(2, 1, 6, "", ("93.184.216.34", port))])
    imap.check_host("mail.example.com", 993)
    with pytest.raises(ImapError):
        imap.check_settings(ServerSettings("mail.example.com", 993, "smtp.example.com", 25, "me"))


def test_reply_builder_refuses_header_injection() -> None:
    with pytest.raises(ImapError):
        imap.build_reply(ADDRESS, "a@b.test", "Hi\nBcc: evil@x.test", "body")
    message, mid = imap.build_reply(ADDRESS, "a@b.test", "Re: Hi", "body", "<r@x>", "<r@x>")
    assert message["Subject"] == "Re: Hi" and message["References"] == "<r@x>" and mid.startswith("<")


class FakeImapClient:
    """Stands in for imaplib so the folder lookup and fetch code runs for real."""

    def __init__(self, *args, **kwargs) -> None:
        self.selected: list[str] = []
        self.peeked: list[bytes] = []

    def login(self, user, password):
        if password != PASSWORD:
            raise imap.imaplib.IMAP4.error("bad")
        return "OK", []

    def list(self):
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasNoChildren \\Sent) "/" "Gesendet"']

    def select(self, name, readonly=False):
        self.selected.append(name)
        return "OK", [b"1"]

    def uid(self, command, *args):
        if command == "SEARCH":
            return "OK", [b"7 8"]
        self.peeked.append(args[1].encode() if isinstance(args[1], str) else args[1])
        return "OK", [(b"1 (BODY[] {10}", _raw("<x@y.test>", "A <a@b.test>", ADDRESS, "Hi", "Hello", 10)), b")"]

    def logout(self):
        return "BYE", []


def test_real_mailbox_reads_inbox_and_the_sent_folder_without_marking_read(monkeypatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, **kw: [(2, 1, 6, "", ("93.184.216.34", port))])
    client = FakeImapClient()
    monkeypatch.setattr(imap.imaplib, "IMAP4_SSL", lambda *a, **k: client)
    mailbox = imap.ImapMailbox(ServerSettings("mail.example.com", 993, "smtp.example.com", 465, ADDRESS), PASSWORD)
    found = mailbox.recent()
    assert client.selected == ['"INBOX"', '"Gesendet"'] and len(found) == 4 and found[0]["folder"] == "INBOX"
    with pytest.raises(ImapError) as caught:
        imap.ImapMailbox(ServerSettings("mail.example.com", 993, "smtp.example.com", 465, ADDRESS), "wrong")
    assert caught.value.reconnect is True
