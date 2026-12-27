"""The part of life called Work is called Work & Interests (D-165).

Only its name changes, for the owner's hobbies and side projects to have a home. The
stored key stays `work`, so nothing on the atlas moves.

Revision ID: 0057
Revises: 0056
"""

from alembic import op

revision = "0057"
down_revision = "0056"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE life_areas SET name = 'Work & Interests' WHERE key = 'work' AND name = 'Work'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE life_areas SET name = 'Work' WHERE key = 'work' AND name = 'Work & Interests'"
    )
