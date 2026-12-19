"""Phase 4 email features: your own categories, quick replies, and suggested tasks."""

from datetime import datetime

from northcrest_db.mail_category import BUILT_IN
from northcrest_db.mail_store import MailNotFound, MailRejected, MailStore
from northcrest_db.mail_tasks import extract_tasks

STARTER_REPLIES = [
    (
        "Got it, looking into it",
        'Hi {{first_name}},\n\nThanks for your message about "{{subject}}". We have it and will get back to you shortly.\n\n{{my_name}}',
    ),
    (
        "Corrected invoice on its way",
        "Hi {{first_name}},\n\nThanks for flagging this. We are fixing the invoice and will send a corrected copy today.\n\n{{my_name}}",
    ),
    (
        "Can we schedule a visit?",
        "Hi {{first_name}},\n\nWe can come out this week. What day and time work best for you?\n\n{{my_name}}",
    ),
]


class MailExtras:
    def __init__(self, store: MailStore) -> None:
        self._store = store
        self._conn = store._conn

    # --- categories ---

    def categories(self) -> list[str]:
        custom = [row["name"] for row in self._store._rows("SELECT name FROM mail_categories ORDER BY name")]
        used = [row["category"] for row in self._store._rows("SELECT DISTINCT category FROM mail_threads")]
        names: dict[str, str] = {}
        for name in [*BUILT_IN, *custom, *used]:
            names.setdefault(name.lower(), name)
        return sorted(names.values(), key=lambda name: (BUILT_IN.index(name) if name in BUILT_IN else len(BUILT_IN), name.lower()))

    def add_category(self, name: str) -> list[str]:
        clean = " ".join(name.split())
        if not clean or len(clean) > 40:
            raise MailRejected("A category name needs 1 to 40 characters")
        if clean.lower() not in {existing.lower() for existing in self.categories()}:
            self._conn.execute("INSERT INTO mail_categories (tenant_id, name) VALUES (app_tenant(), %(name)s)", {"name": clean})
        return self.categories()

    def set_category(self, thread_id: str, name: str | None) -> dict:
        """Pick a category by hand, or pass None to let the rules choose again."""
        if name is None:
            self._store._update(thread_id, "category_manual = false", {})
            self._store.recategorize(thread_id)
            return self._store.thread(thread_id)
        match = next((existing for existing in self.categories() if existing.lower() == name.strip().lower()), None)
        if match is None:
            raise MailRejected("Pick one of your categories, or add it first")
        self._store._update(thread_id, "category = %(name)s, category_manual = true", {"name": match})
        return self._store.thread(thread_id)

    # --- quick replies ---

    def templates(self) -> list[dict]:
        return self._store._rows("SELECT id, name, body FROM mail_templates ORDER BY lower(name)")

    def save_template(self, name: str, body: str) -> list[dict]:
        clean, text = " ".join(name.split()), body.strip()
        if not clean or len(clean) > 60:
            raise MailRejected("A quick reply name needs 1 to 60 characters")
        if not text or len(text) > 4000:
            raise MailRejected("A quick reply needs 1 to 4000 characters")
        self._conn.execute(
            """
            INSERT INTO mail_templates (tenant_id, name, body) VALUES (app_tenant(), %(name)s, %(body)s)
            ON CONFLICT (tenant_id, lower(name)) DO UPDATE SET body = EXCLUDED.body
            """,
            {"name": clean, "body": text},
        )
        return self.templates()

    def delete_template(self, template_id: str) -> list[dict]:
        if self._conn.execute("DELETE FROM mail_templates WHERE id = %(id)s", {"id": template_id}).rowcount == 0:
            raise MailNotFound("That quick reply was not found")
        return self.templates()

    def add_starters(self) -> None:
        for name, body in STARTER_REPLIES:
            self._conn.execute(
                "INSERT INTO mail_templates (tenant_id, name, body) VALUES (app_tenant(), %(name)s, %(body)s) ON CONFLICT DO NOTHING",
                {"name": name, "body": body},
            )

    # --- suggested tasks ---

    def scan(self, thread_id: str, body: str, now: datetime | None = None) -> int:
        """Suggest tasks from one inbound message. A task already suggested (same title) is not added twice."""
        added = 0
        for found in extract_tasks(body, now):
            cursor = self._conn.execute(
                """
                INSERT INTO mail_tasks (tenant_id, thread_id, title, due_at, source_text)
                VALUES (app_tenant(), %(thread)s, %(title)s, %(due)s, %(source)s) ON CONFLICT DO NOTHING
                """,
                {"thread": thread_id, "title": found["title"], "due": found["due_at"], "source": found["source_text"]},
            )
            added += cursor.rowcount
        return added

    def scan_everything(self) -> int:
        rows = self._store._rows("SELECT DISTINCT ON (thread_id) thread_id, body FROM mail_messages WHERE direction = 'in' ORDER BY thread_id, sent_at DESC")
        return sum(self.scan(str(row["thread_id"]), row["body"]) for row in rows)

    def open_tasks(self) -> list[dict]:
        return self._store._rows(
            """
            SELECT k.id, k.title, k.due_at, k.status, k.thread_id, t.subject, u.full_name AS owner_name
            FROM mail_tasks k JOIN mail_threads t ON t.id = k.thread_id LEFT JOIN users u ON u.id = k.owner_id
            WHERE k.status = 'open' ORDER BY k.due_at NULLS LAST, k.created_at
            """
        )

    def add_task(self, thread_id: str, title: str, due_at: datetime | None, owner_id: str | None) -> dict:
        self._store.thread(thread_id)
        clean = " ".join(title.split())
        self._check(clean, owner_id)
        self._conn.execute(
            """
            INSERT INTO mail_tasks (tenant_id, thread_id, title, due_at, owner_id, status)
            VALUES (app_tenant(), %(thread)s, %(title)s, %(due)s, %(owner)s, 'open') ON CONFLICT DO NOTHING
            """,
            {"thread": thread_id, "title": clean, "due": due_at, "owner": owner_id},
        )
        return self._store.thread(thread_id)

    def confirm_task(self, task_id: str, title: str, due_at: datetime | None, owner_id: str | None) -> dict:
        """Accept a suggestion, with any edits to its wording, date or owner. Nothing is a task until a person does this."""
        clean = " ".join(title.split())
        self._check(clean, owner_id)
        return self._task_update(
            task_id,
            "title = %(title)s, due_at = %(due)s, owner_id = %(owner)s, status = 'open'",
            {"title": clean, "due": due_at, "owner": owner_id},
            "status IN ('suggested', 'open')",
        )

    def dismiss_task(self, task_id: str) -> dict:
        return self._task_update(task_id, "status = 'dismissed'", {}, "status IN ('suggested', 'open')")

    def complete_task(self, task_id: str) -> dict:
        return self._task_update(task_id, "status = 'done', completed_at = now()", {}, "status = 'open'")

    def _task_update(self, task_id: str, assignment: str, params: dict, allowed: str) -> dict:
        row = self._conn.execute(
            f"UPDATE mail_tasks SET {assignment} WHERE id = %(id)s AND {allowed} RETURNING thread_id", {**params, "id": task_id}
        ).fetchone()
        if row is None:
            found = self._conn.execute("SELECT 1 FROM mail_tasks WHERE id = %(id)s", {"id": task_id}).fetchone()
            if found is None:
                raise MailNotFound("That task was not found")
            raise MailRejected("That task cannot be changed that way")
        return self._store.thread(str(row["thread_id"]))

    def _check(self, title: str, owner_id: str | None) -> None:
        if not title or len(title) > 200:
            raise MailRejected("A task needs a title of 1 to 200 characters")
        if owner_id and not self._store._rows("SELECT 1 FROM users WHERE id = %(id)s AND deleted_at IS NULL AND role <> 'platform_admin'", {"id": owner_id}):
            raise MailRejected("Pick a person on your team")
