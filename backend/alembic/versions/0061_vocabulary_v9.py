"""Vocabulary version 9: the kinds `condition` and `life_event`, and the turning point
(D-192).

A Situation may be a `condition`: something physical that has a course. An Event may be
a `life_event`: finishing school, a move, a death. Whether an event was a turning point
is two fields in its attributes, so it needs no change here: what the reader thought,
and what the owner says.

Revision ID: 0061
Revises: 0060
"""

from alembic import op

revision = "0061"
down_revision = "0060"
branch_labels = None
depends_on = None

# Written out rather than imported from the generated constraints, so this migration
# keeps meaning the same thing after later vocabulary versions.
_GROUP = "(type = 'group' AND kind IN ('family', 'employer', 'friend_circle', 'other'))"
_BEHAVIOUR = "(type = 'behaviour' AND kind IN ('coping_tool'))"
_TRAIT = "(type = 'trait' AND kind IN ('strength', 'diagnosis', 'physical', 'other'))"
_NEW = (
    "(type = 'situation' AND kind IN ('condition')) OR (type = 'event' AND kind IN ('life_event'))"
)
_REQUIRED = "(type NOT IN ('trait') OR kind IS NOT NULL)"
KINDS_V8 = f"(kind IS NULL OR {_GROUP} OR {_BEHAVIOUR} OR {_TRAIT}) AND {_REQUIRED}"
KINDS_V9 = f"(kind IS NULL OR {_GROUP} OR {_NEW} OR {_BEHAVIOUR} OR {_TRAIT}) AND {_REQUIRED}"


def _constrain(values: str) -> None:
    op.execute("ALTER TABLE nodes DROP CONSTRAINT ck_nodes_kind")
    op.execute(f"ALTER TABLE nodes ADD CONSTRAINT ck_nodes_kind CHECK ({values})")


def upgrade() -> None:
    _constrain(KINDS_V9)


def downgrade() -> None:
    # The version before knows neither kind and neither field.
    op.execute(
        "UPDATE nodes SET kind = NULL WHERE (type = 'situation' AND kind = 'condition') "
        "OR (type = 'event' AND kind = 'life_event')"
    )
    op.execute(
        "UPDATE nodes SET attributes = attributes - 'turning_point' - 'life_turned' "
        "WHERE type = 'event'"
    )
    _constrain(KINDS_V8)
