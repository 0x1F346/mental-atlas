"""Whether the quiet music plays (D-125).

`user_settings.music`: true until the owner turns the music off, and true again when
they turn it back on. It is their choice and nothing else reads it.

Revision ID: 0051
Revises: 0050
"""

from alembic import op

revision = "0051"
down_revision = "0050"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE user_settings ADD COLUMN music boolean NOT NULL DEFAULT true")


def downgrade() -> None:
    op.execute("ALTER TABLE user_settings DROP COLUMN music")
