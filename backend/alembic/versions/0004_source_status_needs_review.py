"""Vocabulary version 2: a source can wait in `needs_review` (D-057, D-059).

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

# Written out here rather than imported from the generated constraints, so that this
# migration keeps meaning the same thing after later vocabulary versions.
STATUSES_V1 = (
    "'uploaded', 'transcribing', 'needs_speaker_check', 'extracting', 'placing', 'ready', 'failed'"
)
STATUSES_V2 = (
    "'uploaded', 'transcribing', 'needs_speaker_check', 'extracting', 'needs_review', "
    "'placing', 'ready', 'failed'"
)


def _replace(statuses: str) -> None:
    op.execute("ALTER TABLE sources DROP CONSTRAINT ck_sources_status")
    op.execute(
        f"ALTER TABLE sources ADD CONSTRAINT ck_sources_status CHECK (status IN ({statuses}))"
    )


def upgrade() -> None:
    _replace(STATUSES_V2)


def downgrade() -> None:
    op.execute("UPDATE sources SET status = 'extracting' WHERE status = 'needs_review'")
    _replace(STATUSES_V1)
