"""The owner's notes on what the pipeline found, and on what it missed (D-179).

`review_notes`: a note on one proposed item, kept by the item's fingerprint so that it is
found again after the source is read anew, as a decision is; or, with no item, something
that should have been found and was not. They go with their source. Nothing reads them but
the review and the report the owner downloads: not the pipeline, and not the companion,
whose role is given no access.

Revision ID: 0059
Revises: 0058
"""

from alembic import op

revision = "0059"
down_revision = "0058"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"
TABLE = "review_notes"

COLUMNS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    source_id uuid NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    item_kind text,
    fingerprint text,
    about text NOT NULL,
    text text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_review_notes_item CHECK ((item_kind IS NULL) = (fingerprint IS NULL)),
    CONSTRAINT ck_review_notes_item_kind
        CHECK (item_kind IS NULL OR item_kind IN ('statement', 'node', 'edge', 'change')),
    CONSTRAINT ck_review_notes_about CHECK (btrim(about) <> '' AND length(about) <= 80),
    CONSTRAINT ck_review_notes_text CHECK (btrim(text) <> '' AND length(text) <= 1000),
    CONSTRAINT uq_review_notes_item UNIQUE (source_id, item_kind, fingerprint)"""


def upgrade() -> None:
    op.execute(f"CREATE TABLE {TABLE} ({COLUMNS}\n)")
    op.execute(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {TABLE}_owner ON {TABLE} "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {TABLE} TO {APP_ROLE}")


def downgrade() -> None:
    op.execute(f"DROP TABLE {TABLE}")
