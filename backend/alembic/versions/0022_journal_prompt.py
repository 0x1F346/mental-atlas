"""The prompt of a guided journal entry (M14-T2, plan v2 section 9.3).

The line Ljós offered is kept beside the entry so it can be shown again. It is never
part of the entry's text: only the owner's writing becomes a source and segments
(rule 13).

Revision ID: 0022
Revises: 0021
"""

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE journal_entries ADD COLUMN prompt text")
    op.execute("ALTER TABLE journal_entries ADD COLUMN prompt_version text")


def downgrade() -> None:
    op.execute("ALTER TABLE journal_entries DROP COLUMN prompt_version")
    op.execute("ALTER TABLE journal_entries DROP COLUMN prompt")
