"""Vocabulary version 8: `resolved`, the source kind `answer`, and proposed changes
(D-143, D-144).

`resolved` is a value of an owner-set field in a node's attributes, so it needs no
change here. `answer` is the owner's typed answer to a question asked after a source.
`change` is a kind of review item: a change to something already in the atlas, which the
pipeline proposes and only the owner's approval makes.

Revision ID: 0053
Revises: 0052
"""

from alembic import op

revision = "0053"
down_revision = "0052"
branch_labels = None
depends_on = None

# Written out rather than imported from the generated constraints, so this migration
# keeps meaning the same thing after later vocabulary versions.
KINDS_V7 = (
    "'therapy_session', 'voice_note', 'journal', 'archive', 'chat', 'check_in', 'note', 'test_data'"
)
KINDS_V8 = KINDS_V7 + ", 'answer'"
ITEMS_BEFORE = "'statement', 'node', 'edge'"
ITEMS_AFTER = ITEMS_BEFORE + ", 'change'"


def _constrain(table: str, name: str, column: str, values: str) -> None:
    op.execute(f"ALTER TABLE {table} DROP CONSTRAINT {name}")
    op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {name} CHECK ({column} IN ({values}))")


def upgrade() -> None:
    _constrain("sources", "ck_sources_kind", "kind", KINDS_V8)
    _constrain("review_decisions", "ck_review_decisions_item_kind", "item_kind", ITEMS_AFTER)


def downgrade() -> None:
    # The version before knows no `resolved`. What was worked through is over, so it is past.
    op.execute(
        "UPDATE nodes SET attributes = jsonb_set(attributes, '{time_status}', '\"past\"') "
        "WHERE attributes->>'time_status' = 'resolved'"
    )
    op.execute("UPDATE user_settings SET review_modes = review_modes - 'answer'")
    op.execute("DELETE FROM review_decisions WHERE item_kind = 'change'")
    op.execute("UPDATE sources SET kind = 'note' WHERE kind = 'answer'")
    _constrain("review_decisions", "ck_review_decisions_item_kind", "item_kind", ITEMS_BEFORE)
    _constrain("sources", "ck_sources_kind", "kind", KINDS_V7)
