"""The library (M27-T1; plan v2 sections 6B and 9.10).

`library_items` is what the owner reads, listens to or watches, with a state and a
reason of their own. `highlights` holds passages from one: `text` is the author's
words and never enters the pipeline (rule 13); the owner's note on it does, as a
source of kind `note` that the row points at.

The companion's role is given nothing on either.

Revision ID: 0045
Revises: 0044
"""

from alembic import op

revision = "0045"
down_revision = "0044"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"
KINDS = "'book', 'article', 'podcast', 'video', 'other'"

ITEMS = f"""
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    kind text NOT NULL,
    title text NOT NULL,
    creator text NOT NULL DEFAULT '',
    state text NOT NULL DEFAULT 'want',
    started_on date,
    finished_on date,
    why text NOT NULL DEFAULT '',
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_library_items_kind CHECK (kind IN ({KINDS})),
    CONSTRAINT ck_library_items_state
        CHECK (state IN ('want', 'reading', 'finished', 'set_aside')),
    CONSTRAINT ck_library_items_title CHECK (btrim(title) <> ''),
    CONSTRAINT ck_library_items_dates
        CHECK (finished_on IS NULL OR started_on IS NULL OR finished_on >= started_on)"""

HIGHLIGHTS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    library_item_id uuid NOT NULL REFERENCES library_items(id) ON DELETE CASCADE,
    text text NOT NULL,
    location text NOT NULL DEFAULT '',
    note_source_id uuid REFERENCES sources(id) ON DELETE SET NULL,
    CONSTRAINT ck_highlights_text CHECK (btrim(text) <> '')"""


def _secure(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_owner ON {table} "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO {APP_ROLE}")


def upgrade() -> None:
    op.execute(f"CREATE TABLE library_items ({ITEMS}\n)")
    _secure("library_items")
    op.execute(f"CREATE TABLE highlights ({HIGHLIGHTS}\n)")
    _secure("highlights")
    op.execute("CREATE INDEX ix_highlights_item ON highlights (library_item_id)")


def downgrade() -> None:
    op.execute("DROP TABLE highlights")
    op.execute("DROP TABLE library_items")
