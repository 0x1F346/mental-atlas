"""Medication and supplements (M21-T1; plan v2 sections 6B and 9.6).

`substances` is what the owner takes; `regimens` is how: the dose exactly as they
typed it, a schedule, since when and why. `intake_events` is what the owner logged
for a dose: taken, skipped or late. `lab_results` is a result they chose to keep,
with a file if they attached one.

All four are the owner's own records. No model writes a row of any of them (rule 15),
and code never parses, converts or compares a dose. The companion's role gets no
grant on any of them.

Revision ID: 0037
Revises: 0036
"""

from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"

SUBSTANCES = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    name text NOT NULL,
    kind text NOT NULL DEFAULT 'medication',
    form text NOT NULL DEFAULT '',
    notes text NOT NULL DEFAULT '',
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_substances_name CHECK (btrim(name) <> ''),
    CONSTRAINT ck_substances_kind
        CHECK (kind IN ('medication', 'supplement', 'hormone', 'other'))"""

REGIMENS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    substance_id uuid NOT NULL REFERENCES substances(id) ON DELETE CASCADE,
    dose_text text NOT NULL,
    schedule jsonb NOT NULL,
    started_on date NOT NULL,
    ended_on date,
    reason_text text NOT NULL DEFAULT '',
    prescriber text NOT NULL DEFAULT '',
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_regimens_dose CHECK (btrim(dose_text) <> ''),
    CONSTRAINT ck_regimens_dates CHECK (ended_on IS NULL OR ended_on >= started_on)"""

INTAKE = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    regimen_id uuid NOT NULL REFERENCES regimens(id) ON DELETE CASCADE,
    due_at timestamptz,
    at timestamptz NOT NULL,
    outcome text NOT NULL,
    note text NOT NULL DEFAULT '',
    CONSTRAINT ck_intake_events_outcome CHECK (outcome IN ('taken', 'skipped', 'late'))"""

LABS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    at timestamptz NOT NULL,
    name text NOT NULL,
    value text NOT NULL DEFAULT '',
    unit text NOT NULL DEFAULT '',
    range_text text NOT NULL DEFAULT '',
    file_key text,
    file_mime text,
    CONSTRAINT ck_lab_results_name CHECK (btrim(name) <> ''),
    CONSTRAINT ck_lab_results_file CHECK ((file_key IS NULL) = (file_mime IS NULL))"""


def _secure(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_owner ON {table} "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO {APP_ROLE}")


def upgrade() -> None:
    op.execute(f"CREATE TABLE substances ({SUBSTANCES}\n)")
    _secure("substances")
    # One entry for one thing, whatever the capitals.
    op.execute("CREATE UNIQUE INDEX uq_substances_name ON substances (user_id, lower(name))")
    op.execute(f"CREATE TABLE regimens ({REGIMENS}\n)")
    _secure("regimens")
    op.execute("CREATE INDEX ix_regimens_substance ON regimens (substance_id, started_on)")
    op.execute(f"CREATE TABLE intake_events ({INTAKE}\n)")
    _secure("intake_events")
    # One answer for one scheduled dose; a dose taken as needed has no due time.
    op.execute(
        "CREATE UNIQUE INDEX uq_intake_events_due ON intake_events (regimen_id, due_at) "
        "WHERE due_at IS NOT NULL"
    )
    op.execute("CREATE INDEX ix_intake_events_at ON intake_events (user_id, at)")
    op.execute(f"CREATE TABLE lab_results ({LABS}\n)")
    _secure("lab_results")
    op.execute("CREATE INDEX ix_lab_results_at ON lab_results (user_id, at)")


def downgrade() -> None:
    op.execute("DROP TABLE lab_results")
    op.execute("DROP TABLE intake_events")
    op.execute("DROP TABLE regimens")
    op.execute("DROP TABLE substances")
