"""Journeys (M25-T1; plan v2 sections 6B and 9.8).

`journeys` is a planned psychedelic or other intensive session of the owner's own:
what they prepared, who sits with them, and the days after. The app supports
preparing and integrating; in the session itself it shows one still screen and no
conversation. `journey_entries` points at what the owner wrote or recorded around
one: each is a source of its own (a `note`, or a voice note recorded in session and
not processed until afterwards).

Beside the plan's columns: `sitter_override_at` is when the owner
said they go ahead with no sitter recorded; `follow_up` is the owner's word that
Ljós may ask about the days after; an entry's `for_therapy` is the owner's mark to
bring it to therapy, and its phase may also be `session`.

The companion's role may read five columns of `journeys` and nothing else: whether one
is in session (the conversation routes are closed while it is), when it ended and
whether the owner asked for a follow-up. It cannot read a word the owner wrote in
one, and has no grant on `journey_entries`.

Revision ID: 0043
Revises: 0042
"""

from alembic import op

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"
COMPANION_ROLE = "atlas_companion"

JOURNEYS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    title text NOT NULL,
    planned_for timestamptz,
    stage text NOT NULL DEFAULT 'preparing',
    intention text NOT NULL DEFAULT '',
    setting text NOT NULL DEFAULT '',
    sitter_name text NOT NULL DEFAULT '',
    sitter_contact text NOT NULL DEFAULT '',
    sitter_override_at timestamptz,
    checklist jsonb NOT NULL DEFAULT '[]'::jsonb,
    grounding_notes text NOT NULL DEFAULT '',
    playlist_url text,
    started_at timestamptz,
    ended_at timestamptz,
    follow_up boolean NOT NULL DEFAULT false,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_journeys_stage
        CHECK (stage IN ('preparing', 'ready', 'in_session', 'integrating', 'closed')),
    CONSTRAINT ck_journeys_title CHECK (btrim(title) <> ''),
    CONSTRAINT ck_journeys_playlist CHECK (playlist_url IS NULL OR playlist_url ~ '^https?://'),
    CONSTRAINT ck_journeys_order
        CHECK (ended_at IS NULL OR (started_at IS NOT NULL AND ended_at >= started_at)),
    CONSTRAINT ck_journeys_started
        CHECK ((stage IN ('preparing', 'ready')) = (started_at IS NULL)),
    CONSTRAINT ck_journeys_sitter CHECK (
        stage = 'preparing' OR btrim(sitter_name) <> '' OR sitter_override_at IS NOT NULL)"""

ENTRIES = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    journey_id uuid NOT NULL REFERENCES journeys(id) ON DELETE CASCADE,
    phase text NOT NULL,
    source_id uuid NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    for_therapy boolean NOT NULL DEFAULT false,
    CONSTRAINT ck_journey_entries_phase CHECK (phase IN ('preparation', 'session', 'integration')),
    CONSTRAINT uq_journey_entries_source UNIQUE (source_id)"""


def _secure(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_owner ON {table} "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO {APP_ROLE}")


def upgrade() -> None:
    op.execute(f"CREATE TABLE journeys ({JOURNEYS}\n)")
    _secure("journeys")
    # One journey in session at a time.
    op.execute(
        "CREATE UNIQUE INDEX uq_journeys_in_session ON journeys (user_id) "
        "WHERE stage = 'in_session'"
    )
    op.execute(
        f"GRANT SELECT (id, user_id, stage, ended_at, follow_up) ON journeys TO {COMPANION_ROLE}"
    )
    op.execute(f"CREATE TABLE journey_entries ({ENTRIES}\n)")
    _secure("journey_entries")
    op.execute("CREATE INDEX ix_journey_entries_journey ON journey_entries (journey_id)")


def downgrade() -> None:
    op.execute("DROP TABLE journey_entries")
    op.execute("DROP TABLE journeys")
