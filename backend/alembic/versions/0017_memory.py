"""Memory for the companion (M11, plan v2 section 6).

`profile_briefs` is a short standing page on what the atlas holds, derived and rebuilt
by the worker. `companion_notes` holds what Ljós noticed live in an owner turn, as an
exact span of that turn, until the pipeline confirms it. A conversation keeps the open
threads of its summary. The companion role reads the brief and writes notes.

Revision ID: 0017
Revises: 0016
"""

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"
COMPANION_ROLE = "atlas_companion"

COMMON = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now()"""

TABLES: dict[str, str] = {
    "profile_briefs": COMMON
    + """,
    body text NOT NULL,
    token_count integer NOT NULL,
    built_from_commit uuid REFERENCES runs(id) ON DELETE SET NULL,
    run_id uuid REFERENCES runs(id) ON DELETE SET NULL,
    built_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_profile_briefs_user UNIQUE (user_id)""",
    "companion_notes": COMMON
    + """,
    conversation_id uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    turn_id uuid NOT NULL REFERENCES conversation_turns(id) ON DELETE CASCADE,
    quote_start integer NOT NULL,
    quote_end integer NOT NULL,
    text text NOT NULL,
    state text NOT NULL DEFAULT 'provisional',
    statement_id uuid REFERENCES statements(id) ON DELETE SET NULL,
    played_back_at timestamptz,
    CONSTRAINT ck_companion_notes_state CHECK (state IN ('provisional', 'linked', 'dismissed')),
    CONSTRAINT ck_companion_notes_span CHECK (quote_start >= 0 AND quote_end > quote_start)""",
}


def upgrade() -> None:
    for name, body in TABLES.items():
        op.execute(f"CREATE TABLE {name} ({body}\n)")
        op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {name}_owner ON {name} "
            "USING (user_id = atlas_current_user_id()) "
            "WITH CHECK (user_id = atlas_current_user_id())"
        )
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {name} TO {APP_ROLE}")
        op.execute(f"GRANT SELECT ON {name} TO {COMPANION_ROLE}")
    op.execute(f"GRANT INSERT, UPDATE ON companion_notes TO {COMPANION_ROLE}")
    op.execute("CREATE INDEX ix_companion_notes_turn ON companion_notes (turn_id)")
    op.execute("ALTER TABLE conversations ADD COLUMN open_threads jsonb NOT NULL DEFAULT '[]'")


def downgrade() -> None:
    op.execute("ALTER TABLE conversations DROP COLUMN open_threads")
    for name in reversed(list(TABLES)):
        op.execute(f"DROP TABLE {name}")
