"""A conversation whose source the owner deleted stays retracted (review 2026-12).

Deleting a `chat` source left its conversation looking like one that had never been
batched, so the next request to batch it made a new source from every old owner turn.
`retracted_at` marks such a conversation: it is ended, it is never batched again, and
nothing of it (summary, open threads, notes) is read into a greeting, a prompt or a
model's context. No row is removed by this migration or by the mark.

Revision ID: 0026
Revises: 0025
"""

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE conversations ADD COLUMN retracted_at timestamptz")


def downgrade() -> None:
    op.execute("ALTER TABLE conversations DROP COLUMN retracted_at")
