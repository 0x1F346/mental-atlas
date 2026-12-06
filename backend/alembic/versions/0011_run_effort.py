"""The reasoning effort a run asked for (M6F-T12, D-083).

Revision ID: 0011
Revises: 0010
"""

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE runs ADD COLUMN effort text")


def downgrade() -> None:
    op.execute("ALTER TABLE runs DROP COLUMN effort")
