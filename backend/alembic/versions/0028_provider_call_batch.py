"""A provider call answered through the batch interface is marked (M16-T2).

Bulk extraction sends its model calls as batches, which cost half. The mark lets the
cost of a source be worked out from its stored calls as before. Counts only.

Revision ID: 0028
Revises: 0027
"""

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE provider_calls ADD COLUMN batch boolean NOT NULL DEFAULT false")


def downgrade() -> None:
    op.execute("ALTER TABLE provider_calls DROP COLUMN batch")
