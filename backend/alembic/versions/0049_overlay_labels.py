"""Framework overlays (M29-T2; v1 plan phase 4).

"A new `overlay_labels` table maps core concepts to a framework's terms. The core
vocabulary does not change, and overlays can be toggled on the map." One row is one
concept type's name in one framework, for one owner. Nothing in the atlas points at
these rows and no job reads them: they change what a type is called on screen.

Revision ID: 0049
Revises: 0048
"""

from alembic import op

revision = "0049"
down_revision = "0048"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"

OVERLAY_LABELS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    framework text NOT NULL,
    node_type text NOT NULL,
    term text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_overlay_labels_framework CHECK (framework ~ '^[a-z0-9_]{1,40}$'),
    CONSTRAINT ck_overlay_labels_term CHECK (btrim(term) <> '' AND length(term) <= 60),
    CONSTRAINT uq_overlay_labels UNIQUE (user_id, framework, node_type)"""


def upgrade() -> None:
    op.execute(f"CREATE TABLE overlay_labels ({OVERLAY_LABELS}\n)")
    op.execute("ALTER TABLE overlay_labels ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY overlay_labels_owner ON overlay_labels "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON overlay_labels TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP TABLE overlay_labels")
