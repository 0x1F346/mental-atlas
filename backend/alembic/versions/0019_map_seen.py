"""When the owner last opened the map (M12-T5, plan v2 section 8.9).

The return greeting may mention what is new on the map "since they last looked". This
is the time it compares with. It is never shown and counts nothing (rule 17).

Revision ID: 0019
Revises: 0018
"""

from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE companion_state ADD COLUMN map_seen_at timestamptz")


def downgrade() -> None:
    op.execute("ALTER TABLE companion_state DROP COLUMN map_seen_at")
