"""Batches of a chat source (M10, plan v2 section 6).

A `chat` source grows. A run of a batch covers a range of its segments, both ends
included; a run of a whole source leaves both empty. The key of a stage's run gains
the range.

Revision ID: 0016
Revises: 0015
"""

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE runs ADD COLUMN segment_from integer, ADD COLUMN segment_to integer")
    op.execute(
        "ALTER TABLE runs ADD CONSTRAINT ck_runs_segment_range CHECK ("
        "(segment_from IS NULL AND segment_to IS NULL) OR "
        "(segment_from IS NOT NULL AND segment_to IS NOT NULL AND segment_from >= 0 "
        "AND segment_to >= segment_from))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE runs DROP CONSTRAINT ck_runs_segment_range")
    op.execute("ALTER TABLE runs DROP COLUMN segment_from, DROP COLUMN segment_to")
