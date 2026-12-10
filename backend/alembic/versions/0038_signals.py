"""Body signals (M22-T1; plan v2 sections 6B and 9.6).

`signal_series` is one measure the owner keeps: steps, sleep, weight, anything.
`signal_points` is its values over time. `signal_imports` is the record of one file
the owner brought in.

A point is written by the owner's own entry or by an importer reading the owner's
own file. No model writes one and nothing infers one (rule 15). The companion's role
gets no grant on any of the three.

Revision ID: 0038
Revises: 0037
"""

from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"

SERIES = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    key text NOT NULL,
    name text NOT NULL,
    unit text NOT NULL DEFAULT '',
    origin text NOT NULL,
    importer text,
    visible boolean NOT NULL DEFAULT false,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_signal_series_key CHECK (key ~ '^[a-z0-9][a-z0-9_]{0,59}$'),
    CONSTRAINT ck_signal_series_name CHECK (btrim(name) <> ''),
    CONSTRAINT ck_signal_series_origin CHECK (origin IN ('manual', 'import')),
    CONSTRAINT uq_signal_series_key UNIQUE (user_id, key)"""

IMPORTS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    importer text NOT NULL,
    file_key text,
    status text NOT NULL DEFAULT 'waiting',
    error text,
    range_from timestamptz,
    range_to timestamptz,
    points_read integer NOT NULL DEFAULT 0,
    points_added integer NOT NULL DEFAULT 0,
    finished_at timestamptz,
    CONSTRAINT ck_signal_imports_importer CHECK (importer IN ('apple_health', 'csv')),
    CONSTRAINT ck_signal_imports_status
        CHECK (status IN ('waiting', 'queued', 'done', 'failed'))"""

POINTS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    series_id uuid NOT NULL REFERENCES signal_series(id) ON DELETE CASCADE,
    at timestamptz NOT NULL,
    value double precision NOT NULL,
    import_id uuid REFERENCES signal_imports(id) ON DELETE SET NULL,
    CONSTRAINT ck_signal_points_value
        CHECK (value = value AND value > '-Infinity' AND value < 'Infinity'),
    CONSTRAINT uq_signal_points_at UNIQUE (series_id, at)"""


def _secure(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_owner ON {table} "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO {APP_ROLE}")


def upgrade() -> None:
    op.execute(f"CREATE TABLE signal_series ({SERIES}\n)")
    _secure("signal_series")
    op.execute(f"CREATE TABLE signal_imports ({IMPORTS}\n)")
    _secure("signal_imports")
    op.execute(f"CREATE TABLE signal_points ({POINTS}\n)")
    _secure("signal_points")


def downgrade() -> None:
    op.execute("DROP TABLE signal_points")
    op.execute("DROP TABLE signal_imports")
    op.execute("DROP TABLE signal_series")
