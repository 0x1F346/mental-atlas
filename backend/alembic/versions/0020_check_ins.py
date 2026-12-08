"""Check-ins (M13-T1, plan v2 sections 6B and 9.2), with vocabulary version 5.

`check_ins` is the first signal table: numbers the owner entered, never inferred and
never written by a model (rule 15). The free-text note is not stored here. It becomes
a source of the new kind `check_in` (D-059) and goes through the pipeline; the row
only points at it. The companion role may read check-ins and cannot write them.

Revision ID: 0020
Revises: 0019
"""

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"
COMPANION_ROLE = "atlas_companion"

# Written out rather than imported from the generated constraints, so this migration
# keeps meaning the same thing after later vocabulary versions.
KINDS_V4 = "'therapy_session', 'voice_note', 'journal', 'archive', 'chat'"
KINDS_V5 = KINDS_V4 + ", 'check_in'"

CHECK_INS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    at timestamptz NOT NULL DEFAULT now(),
    mood smallint NOT NULL,
    energy smallint NOT NULL,
    sleep_hours numeric(3, 1),
    sleep_quality smallint,
    tags text[] NOT NULL DEFAULT '{}',
    note_source_id uuid REFERENCES sources(id) ON DELETE SET NULL,
    CONSTRAINT ck_check_ins_mood CHECK (mood BETWEEN 1 AND 5),
    CONSTRAINT ck_check_ins_energy CHECK (energy BETWEEN 1 AND 5),
    CONSTRAINT ck_check_ins_sleep_hours CHECK (sleep_hours BETWEEN 0 AND 24),
    CONSTRAINT ck_check_ins_sleep_quality CHECK (sleep_quality BETWEEN 1 AND 5)"""


def _kinds(kinds: str) -> None:
    op.execute("ALTER TABLE sources DROP CONSTRAINT ck_sources_kind")
    op.execute(f"ALTER TABLE sources ADD CONSTRAINT ck_sources_kind CHECK (kind IN ({kinds}))")


def upgrade() -> None:
    _kinds(KINDS_V5)
    op.execute(f"CREATE TABLE check_ins ({CHECK_INS}\n)")
    op.execute("ALTER TABLE check_ins ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY check_ins_owner ON check_ins "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON check_ins TO {APP_ROLE}")
    op.execute(f"GRANT SELECT ON check_ins TO {COMPANION_ROLE}")
    op.execute("CREATE INDEX ix_check_ins_user_at ON check_ins (user_id, at DESC)")


def downgrade() -> None:
    op.execute("DROP TABLE check_ins")
    op.execute("DELETE FROM sources WHERE kind = 'check_in'")
    _kinds(KINDS_V4)
