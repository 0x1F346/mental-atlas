"""The part of life called Body and health is called Body & Health (D-173).

Only its name changes, to read like Work & Interests. The stored key stays
`body_health`, so nothing on the atlas moves.

Revision ID: 0058
Revises: 0057
"""

from alembic import op

revision = "0058"
down_revision = "0057"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE life_areas SET name = 'Body & Health' "
        "WHERE key = 'body_health' AND name = 'Body and health'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE life_areas SET name = 'Body and health' "
        "WHERE key = 'body_health' AND name = 'Body & Health'"
    )
