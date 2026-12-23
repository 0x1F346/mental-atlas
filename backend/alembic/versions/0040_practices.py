"""Vocabulary version 7 with the source kind `note`; practices (M24-T1; D-059; plan
v2 sections 3, 6B and 9.7).

`note` is the owner's own note on a practice, a journey, an experiment or a library
item. It is a small text source and takes the path a journal entry takes.

`practices` is the owner's library of things to do: a built-in script, a link to an
app of their own, or a script generated from their atlas. `practice_sessions` is one
time a practice was done: start, end, an optional check-in before and after, and an
optional note. A session is the owner's own record and is never inferred (rule 15).
The companion's role gets no grant on either table.

Revision ID: 0040
Revises: 0039
"""

from alembic import op

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"

# Written out rather than imported from the generated constraints, so this migration
# keeps meaning the same thing after later vocabulary versions.
KINDS_V6 = "'therapy_session', 'voice_note', 'journal', 'archive', 'chat', 'check_in', 'test_data'"
KINDS_V7 = (
    "'therapy_session', 'voice_note', 'journal', 'archive', 'chat', 'check_in', 'note', 'test_data'"
)

PRACTICES = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    kind text NOT NULL,
    title text NOT NULL,
    origin text NOT NULL,
    built_in_key text,
    script text NOT NULL DEFAULT '',
    audio_key text,
    url text,
    minutes integer,
    run_id uuid REFERENCES runs(id) ON DELETE SET NULL,
    status text NOT NULL DEFAULT 'ready',
    reviewed_at timestamptz,
    coping_tool_id uuid REFERENCES nodes(id) ON DELETE SET NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_practices_kind CHECK (kind IN ('meditation', 'breathwork', 'guided', 'other')),
    CONSTRAINT ck_practices_origin CHECK (origin IN ('built_in', 'generated', 'link')),
    CONSTRAINT ck_practices_status CHECK (status IN ('draft', 'ready')),
    CONSTRAINT ck_practices_title CHECK (btrim(title) <> ''),
    CONSTRAINT ck_practices_minutes CHECK (minutes IS NULL OR minutes BETWEEN 1 AND 240),
    CONSTRAINT ck_practices_url CHECK (url IS NULL OR url ~ '^https?://'),
    CONSTRAINT uq_practices_built_in UNIQUE (user_id, built_in_key)"""

SESSIONS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    practice_id uuid NOT NULL REFERENCES practices(id) ON DELETE CASCADE,
    started_at timestamptz NOT NULL DEFAULT now(),
    ended_at timestamptz,
    before_check_in_id uuid REFERENCES check_ins(id) ON DELETE SET NULL,
    after_check_in_id uuid REFERENCES check_ins(id) ON DELETE SET NULL,
    note_source_id uuid REFERENCES sources(id) ON DELETE SET NULL,
    CONSTRAINT ck_practice_sessions_order CHECK (ended_at IS NULL OR ended_at >= started_at)"""


def _kinds(kinds: str) -> None:
    op.execute("ALTER TABLE sources DROP CONSTRAINT ck_sources_kind")
    op.execute(f"ALTER TABLE sources ADD CONSTRAINT ck_sources_kind CHECK (kind IN ({kinds}))")


def _secure(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_owner ON {table} "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO {APP_ROLE}")


def upgrade() -> None:
    _kinds(KINDS_V7)
    op.execute(f"CREATE TABLE practices ({PRACTICES}\n)")
    _secure("practices")
    op.execute(f"CREATE TABLE practice_sessions ({SESSIONS}\n)")
    _secure("practice_sessions")
    op.execute(
        "CREATE INDEX ix_practice_sessions_started ON practice_sessions (user_id, started_at)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE practice_sessions")
    op.execute("DROP TABLE practices")
    # A note has no kind to go back to; it becomes a journal entry, which it resembles.
    op.execute("UPDATE sources SET kind = 'journal' WHERE kind = 'note'")
    op.execute("UPDATE user_settings SET review_modes = review_modes - 'note'")
    _kinds(KINDS_V6)
