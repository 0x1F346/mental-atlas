"""The export log (M19; plan v2 sections 6B and 9.13).

One row for every export the owner asked for: what kind it was, which curated profile
if any, where its file is kept, and how the work went. "Every export logged" is this
table. It holds counts and codes, never content.

The companion's role gets no grant: Ljós has no use for what left the space.

Revision ID: 0030
Revises: 0029
"""

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"

EXPORTS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    kind text NOT NULL,
    profile text,
    options jsonb NOT NULL DEFAULT '{}',
    file_key text,
    requested_at timestamptz NOT NULL DEFAULT now(),
    status text NOT NULL DEFAULT 'queued',
    error text,
    finished_at timestamptz,
    bytes bigint,
    counts jsonb NOT NULL DEFAULT '{}',
    CONSTRAINT ck_exports_kind CHECK (kind IN ('full', 'curated')),
    CONSTRAINT ck_exports_profile CHECK ((kind = 'curated') = (profile IS NOT NULL)),
    CONSTRAINT ck_exports_status CHECK (status IN ('queued', 'running', 'done', 'failed'))"""


def upgrade() -> None:
    op.execute(f"CREATE TABLE exports ({EXPORTS}\n)")
    op.execute("ALTER TABLE exports ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY exports_owner ON exports "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON exports TO {APP_ROLE}")
    op.execute("CREATE INDEX ix_exports_requested ON exports (requested_at)")


def downgrade() -> None:
    op.execute("DROP TABLE exports")
