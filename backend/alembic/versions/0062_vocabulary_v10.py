"""Vocabulary version 10: where a feeling came from, and what led to a situation (D-205).

A feeling or a sensation may be the start of CAME_FROM, and a situation may be the end
of LED_TO. Both were things the owner said outright in a real session and the
vocabulary had no place for.

The endpoint rules live in one trigger function. Its new rows are added to the function
as it stands, so this migration keeps meaning the same thing after later versions.

Revision ID: 0062
Revises: 0061
"""

from alembic import op

revision = "0062"
down_revision = "0061"
branch_labels = None
depends_on = None

CORE = (
    "person", "group", "situation", "event", "feeling", "sensation", "belief",
    "behaviour", "need", "value", "goal", "trait", "role",
)  # fmt: skip
NEW = [
    *(("CAME_FROM", start, end) for start in ("feeling", "sensation")
      for end in ("event", "person", "group", "situation")),
    *(("LED_TO", start, "situation") for start in CORE),
]  # fmt: skip
ROWS = "".join(f"\n            ('{rel}','{start}','{end}')," for rel, start, end in NEW)
ANCHOR = "FROM (VALUES"

_REWRITE = """
DO $do$
DECLARE
    body text;
BEGIN
    SELECT pg_get_functiondef('atlas_check_edge_endpoints()'::regprocedure) INTO body;
    IF position({old} IN body) = 0 THEN
        RAISE EXCEPTION 'the endpoint function is not in the shape this migration expects';
    END IF;
    EXECUTE replace(body, {old}, {new});
END
$do$
"""


def _quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def upgrade() -> None:
    op.execute(_REWRITE.format(old=_quote(ANCHOR), new=_quote(ANCHOR + ROWS)))


def downgrade() -> None:
    # Connections already stored stay: the function checks only what is written after.
    op.execute(_REWRITE.format(old=_quote(ANCHOR + ROWS), new=_quote(ANCHOR)))
