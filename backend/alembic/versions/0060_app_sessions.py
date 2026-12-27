"""Signing in from the phone app (D-181).

`sessions.device`: what the phone is called, for a session that belongs to the app. The
owner sees it in Settings and can end it there, as when a phone is lost. A session in a
browser has none.

Revision ID: 0060
Revises: 0059
"""

from alembic import op

revision = "0060"
down_revision = "0059"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE sessions ADD COLUMN device text, "
        "ADD CONSTRAINT ck_sessions_device "
        "CHECK (device IS NULL OR (btrim(device) <> '' AND length(device) <= 60))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE sessions DROP COLUMN device")
