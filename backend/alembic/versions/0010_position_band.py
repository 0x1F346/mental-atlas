"""The band a landmark was placed in (M6F-T8).

`map_positions.band`: 0 core, 1 middle, 2 rim, by how many sources the concept appears
in. Null for the owner's own concept, and for positions of layout version 1, which
are placed again under version 2 the next time placement runs.

Revision ID: 0010
Revises: 0009
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE map_positions ADD COLUMN band smallint")


def downgrade() -> None:
    op.execute("ALTER TABLE map_positions DROP COLUMN band")
