"""What a generated practice was written around (M24-T3).

`practices.cited` holds the ids of the atlas items a generated script cites, so the
owner can see what it was written from when they read the draft. Only ids: a name is
read from the atlas when shown, so a deleted item is never shown again (rule 19).

Revision ID: 0041
Revises: 0040
"""

from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE practices ADD COLUMN cited jsonb NOT NULL DEFAULT '[]'::jsonb")


def downgrade() -> None:
    op.execute("ALTER TABLE practices DROP COLUMN cited")
