"""One concept in more than one life area (M6F-T7, D-082).

`nodes.also_in`: the other life areas the owner says a concept belongs to.
`map_positions.area`: null for a concept's own position, or the life area of an echo
of it. A concept has one own position per layout, and at most one echo per area.

Revision ID: 0009
Revises: 0008
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE nodes ADD COLUMN also_in text[] NOT NULL DEFAULT '{}'")
    op.execute("ALTER TABLE map_positions ADD COLUMN area text")
    op.execute("ALTER TABLE map_positions DROP CONSTRAINT uq_map_positions")
    op.execute(
        "CREATE UNIQUE INDEX uq_map_positions ON map_positions (layout_id, node_id) "
        "WHERE area IS NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_map_positions_echo ON map_positions (layout_id, node_id, area) "
        "WHERE area IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DELETE FROM map_positions WHERE area IS NOT NULL")
    op.execute("DROP INDEX uq_map_positions_echo")
    op.execute("DROP INDEX uq_map_positions")
    op.execute(
        "ALTER TABLE map_positions ADD CONSTRAINT uq_map_positions UNIQUE (layout_id, node_id)"
    )
    op.execute("ALTER TABLE map_positions DROP COLUMN area")
    op.execute("ALTER TABLE nodes DROP COLUMN also_in")
