"""Texts that restate the visit: add the {next_step} wording to the first-reply text companies have not changed

Revision ID: 0074_booking_confirmation_text
Revises: 0073_mail_webhook
"""

from alembic import op

revision = "0074_booking_confirmation_text"
down_revision = "0073_mail_webhook"
branch_labels = None
depends_on = None

OLD = "Hi {first_name}, this is {company}. Thanks for reaching out. What day works best for a visit? Reply STOP to opt out."
NEW = "Hi {first_name}, this is {company}. Thanks for reaching out. {next_step} Reply STOP to opt out."


def upgrade() -> None:
    # Only a text nobody edited is changed. A company's own wording stays exactly as they wrote it.
    op.execute(f"UPDATE sms_automations SET body = '{NEW}' WHERE key = 'new_lead' AND body = '{OLD}'")


def downgrade() -> None:
    op.execute(f"UPDATE sms_automations SET body = '{OLD}' WHERE key = 'new_lead' AND body = '{NEW}'")
