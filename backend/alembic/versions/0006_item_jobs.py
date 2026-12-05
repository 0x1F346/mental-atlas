"""Item jobs: an owner's edit, delete, restore, merge or split runs on the worker and
belongs to no source, so a job's source becomes optional.

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE jobs ALTER COLUMN source_id DROP NOT NULL")
    op.execute(
        "ALTER TABLE jobs ADD CONSTRAINT ck_jobs_source "
        "CHECK (source_id IS NOT NULL OR stage = 'item')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM jobs WHERE source_id IS NULL")
    op.execute("ALTER TABLE jobs DROP CONSTRAINT ck_jobs_source")
    op.execute("ALTER TABLE jobs ALTER COLUMN source_id SET NOT NULL")
