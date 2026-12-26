"""Which of the short explanations over the atlas the owner has put away (D-153).

`user_settings.hints_seen`: their names. Each is shown once, until it is in this list.

Revision ID: 0056
Revises: 0055
"""

from alembic import op

revision = "0056"
down_revision = "0055"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE user_settings ADD COLUMN hints_seen text[] NOT NULL DEFAULT '{}'")


def downgrade() -> None:
    op.execute("ALTER TABLE user_settings DROP COLUMN hints_seen")
