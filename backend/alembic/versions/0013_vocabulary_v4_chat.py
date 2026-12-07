"""Vocabulary version 4: the source kind `chat` and the source status `open` (D-059).

Revision ID: 0013
Revises: 0012
"""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

# Written out rather than imported from the generated constraints, so this migration
# keeps meaning the same thing after later vocabulary versions.
KINDS_V3 = "'therapy_session', 'voice_note', 'journal', 'archive'"
KINDS_V4 = KINDS_V3 + ", 'chat'"
STATUSES_V3 = (
    "'uploaded', 'transcribing', 'needs_speaker_check', 'extracting', 'needs_review', "
    "'placing', 'ready', 'failed'"
)
STATUSES_V4 = "'open', " + STATUSES_V3


def _replace(kinds: str, statuses: str) -> None:
    op.execute("ALTER TABLE sources DROP CONSTRAINT ck_sources_kind")
    op.execute(f"ALTER TABLE sources ADD CONSTRAINT ck_sources_kind CHECK (kind IN ({kinds}))")
    op.execute("ALTER TABLE sources DROP CONSTRAINT ck_sources_status")
    op.execute(
        f"ALTER TABLE sources ADD CONSTRAINT ck_sources_status CHECK (status IN ({statuses}))"
    )


def upgrade() -> None:
    _replace(KINDS_V4, STATUSES_V4)


def downgrade() -> None:
    op.execute("DELETE FROM sources WHERE kind = 'chat'")
    op.execute("UPDATE sources SET status = 'uploaded' WHERE status = 'open'")
    _replace(KINDS_V3, STATUSES_V3)
