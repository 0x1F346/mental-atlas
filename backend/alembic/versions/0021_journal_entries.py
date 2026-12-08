"""Journal entries (M14-T1, plan v2 section 9.3).

An entry is the owner's own writing while it is being written, and afterwards the
record of how it came in. Nothing of a draft is in the atlas: when the owner says it is
done, its text becomes a source of kind `journal` and takes the pipeline and the review
window like any other. An entry that was spoken or uploaded points at its source from
the start. The companion role is given nothing here: a journal entry reaches Ljós only
through the atlas, after the owner's review.

Revision ID: 0021
Revises: 0020
"""

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"

JOURNAL_ENTRIES = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    occurred_at timestamptz NOT NULL DEFAULT now(),
    way text NOT NULL,
    title text,
    body text NOT NULL DEFAULT '',
    source_id uuid REFERENCES sources(id) ON DELETE CASCADE,
    finished_at timestamptz,
    CONSTRAINT ck_journal_entries_way
        CHECK (way IN ('written', 'guided', 'spoken', 'page', 'file'))"""


def upgrade() -> None:
    op.execute(f"CREATE TABLE journal_entries ({JOURNAL_ENTRIES}\n)")
    op.execute("ALTER TABLE journal_entries ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY journal_entries_owner ON journal_entries "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON journal_entries TO {APP_ROLE}")
    op.execute(
        "CREATE INDEX ix_journal_entries_user_at ON journal_entries (user_id, occurred_at DESC)"
    )
    # One entry per source.
    op.execute(
        "CREATE UNIQUE INDEX uq_journal_entries_source ON journal_entries (source_id) "
        "WHERE source_id IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP TABLE journal_entries")
