"""Constellations the owner can name and write on (D-137).

`constellations`: the owner's name and note for one constellation of the map. Which
concepts are in it is worked out from the live atlas on every read and is not kept
here as truth; `member_ids` is what the words were written about, so they can follow
a constellation whose middle has moved.
`constellation_edits`: every change to a name or a note, with what was there before.
Append only.

The companion's role may read the constellations and the themes some of them draw, as
it reads the rest of the atlas, and may write neither.

Revision ID: 0052
Revises: 0051
"""

from alembic import op

revision = "0052"
down_revision = "0051"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"
COMPANION_ROLE = "atlas_companion"
# What Ljós reads to know a constellation, and never writes (rule 12): the owner's words
# on it, and the themes some of them draw.
COMPANION_READS = ("constellations", "themes", "theme_members")
AREAS = "'love', 'family', 'friendships', 'work', 'body_health', 'self'"

CONSTELLATIONS = f"""
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    anchor_kind text NOT NULL,
    anchor_id uuid NOT NULL,
    life_area text NOT NULL,
    name text,
    note text,
    member_ids uuid[] NOT NULL DEFAULT '{{}}',
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_constellations_anchor_kind CHECK (anchor_kind IN ('theme', 'hub')),
    CONSTRAINT ck_constellations_life_area CHECK (life_area IN ({AREAS})),
    CONSTRAINT ck_constellations_name
        CHECK (name IS NULL OR (btrim(name) <> '' AND length(name) <= 80)),
    CONSTRAINT ck_constellations_note
        CHECK (note IS NULL OR (btrim(note) <> '' AND length(note) <= 2000)),
    CONSTRAINT uq_constellations_anchor UNIQUE (user_id, anchor_kind, anchor_id)"""

EDITS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    constellation_id uuid NOT NULL REFERENCES constellations(id) ON DELETE CASCADE,
    before jsonb NOT NULL,
    after jsonb NOT NULL,
    edited_at timestamptz NOT NULL DEFAULT now()"""


def upgrade() -> None:
    for table, columns in (("constellations", CONSTELLATIONS), ("constellation_edits", EDITS)):
        op.execute(f"CREATE TABLE {table} ({columns}\n)")
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_owner ON {table} "
            "USING (user_id = atlas_current_user_id()) "
            "WITH CHECK (user_id = atlas_current_user_id())"
        )
    op.execute(
        "CREATE INDEX ix_constellation_edits_constellation "
        "ON constellation_edits (constellation_id)"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON constellations TO {APP_ROLE}")
    # The log is never changed. It is deleted only with everything else (erase, restore).
    op.execute(f"GRANT SELECT, INSERT, DELETE ON constellation_edits TO {APP_ROLE}")
    for table in COMPANION_READS:
        op.execute(f"GRANT SELECT ON {table} TO {COMPANION_ROLE}")


def downgrade() -> None:
    for table in COMPANION_READS[1:]:
        op.execute(f"REVOKE SELECT ON {table} FROM {COMPANION_ROLE}")
    op.execute("DROP TABLE constellation_edits")
    op.execute("DROP TABLE constellations")
