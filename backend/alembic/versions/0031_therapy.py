"""Therapy appointments and homework (M20-T1; plan v2 sections 6B and 9.4).

`therapy_appointments` holds when the owner sees their therapist, the recording of
that session once there is one, and the owner's own notes to take along.
`homework_items` is the short list of what the owner means to do between sessions.
Both are the owner's own records: entered by them, or proposed to them and accepted.
Neither is part of the atlas, and no model writes a row of either.

The companion's role gets no grant on either table.

Revision ID: 0031
Revises: 0030
"""

from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"

APPOINTMENTS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    at timestamptz NOT NULL,
    source_id uuid REFERENCES sources(id) ON DELETE SET NULL,
    notes_for_session text NOT NULL DEFAULT '',
    updated_at timestamptz NOT NULL DEFAULT now()"""

HOMEWORK = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    text text NOT NULL,
    from_source_id uuid REFERENCES sources(id) ON DELETE SET NULL,
    from_statement_id uuid REFERENCES statements(id) ON DELETE SET NULL,
    due_on date,
    state text NOT NULL DEFAULT 'open',
    outcome_source_id uuid REFERENCES sources(id) ON DELETE SET NULL,
    origin text NOT NULL DEFAULT 'owner',
    updated_at timestamptz NOT NULL DEFAULT now(),
    done_at timestamptz,
    CONSTRAINT ck_homework_items_text CHECK (btrim(text) <> ''),
    CONSTRAINT ck_homework_items_state
        CHECK (state IN ('proposed', 'open', 'done', 'dropped')),
    CONSTRAINT ck_homework_items_origin
        CHECK (origin IN ('owner', 'intention', 'therapist')),
    CONSTRAINT ck_homework_items_done CHECK ((state = 'done') = (done_at IS NOT NULL))"""


def _secure(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_owner ON {table} "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO {APP_ROLE}")


def upgrade() -> None:
    op.execute(f"CREATE TABLE therapy_appointments ({APPOINTMENTS}\n)")
    _secure("therapy_appointments")
    op.execute("CREATE INDEX ix_therapy_appointments_at ON therapy_appointments (user_id, at)")
    # One recording belongs to one appointment.
    op.execute(
        "CREATE UNIQUE INDEX uq_therapy_appointments_source ON therapy_appointments (source_id) "
        "WHERE source_id IS NOT NULL"
    )
    op.execute(f"CREATE TABLE homework_items ({HOMEWORK}\n)")
    _secure("homework_items")
    op.execute("CREATE INDEX ix_homework_items_state ON homework_items (user_id, state)")


def downgrade() -> None:
    op.execute("DROP TABLE homework_items")
    op.execute("DROP TABLE therapy_appointments")
