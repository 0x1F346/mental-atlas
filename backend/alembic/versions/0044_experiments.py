"""Experiments (M26-T1; plan v2 sections 6B and 9.9).

"I'm trying X for four weeks." An experiment is the owner's own: a title, the question
it tests, the atlas items it concerns, a signal to watch, and dates. At the end the
owner says how it went; that answer is a source of kind `note`, and this row points
at it.

`series_key` names what is watched: the key of a series of the owner's, or one of
the check-in's own measures written `check_in.mood`. It is not a foreign key: a
series may be removed and brought in again, and the experiment keeps its name.

Beside the plan's columns: `closed_at` is when the owner closed it.

The companion's role may read five columns: the title, the day it ends, its state and
whether the owner has said how it went. Ljós may then ask how it went (section 9.9).
He is not given the question, the items or the signal.

Revision ID: 0044
Revises: 0043
"""

from alembic import op

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"
COMPANION_ROLE = "atlas_companion"

EXPERIMENTS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    title text NOT NULL,
    question text NOT NULL DEFAULT '',
    linked_node_ids jsonb NOT NULL DEFAULT '[]'::jsonb,
    series_key text,
    starts_on date NOT NULL,
    ends_on date NOT NULL,
    state text NOT NULL DEFAULT 'running',
    outcome_source_id uuid REFERENCES sources(id) ON DELETE SET NULL,
    closed_at timestamptz,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_experiments_state CHECK (state IN ('running', 'closed')),
    CONSTRAINT ck_experiments_title CHECK (btrim(title) <> ''),
    CONSTRAINT ck_experiments_dates CHECK (ends_on >= starts_on),
    CONSTRAINT ck_experiments_closed CHECK ((state = 'closed') = (closed_at IS NOT NULL)),
    CONSTRAINT ck_experiments_series CHECK (
        series_key IS NULL
        OR series_key ~ '^[a-z0-9][a-z0-9_]{0,59}$'
        OR series_key IN (
            'check_in.mood', 'check_in.energy', 'check_in.sleep_hours',
            'check_in.sleep_quality')),
    CONSTRAINT ck_experiments_linked CHECK (jsonb_typeof(linked_node_ids) = 'array')"""


def upgrade() -> None:
    op.execute(f"CREATE TABLE experiments ({EXPERIMENTS}\n)")
    op.execute("ALTER TABLE experiments ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY experiments_owner ON experiments "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON experiments TO {APP_ROLE}")
    op.execute(
        "GRANT SELECT (id, user_id, title, ends_on, state, outcome_source_id) "
        f"ON experiments TO {COMPANION_ROLE}"
    )


def downgrade() -> None:
    op.execute("DROP TABLE experiments")
