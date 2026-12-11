"""Recommendations (M27-T3; plan v2 sections 6B and 9.10).

Derived: a job proposes titles with the atlas items that prompted each, under a run,
and a recommendation goes with its run. Only a title that the title search found is
ever stored.

Beside the plan's columns: `library_item_id` is the library item a saved suggestion
became, and `decided_at` when the owner saved or dismissed it.

The companion's role is given nothing on it.

Revision ID: 0046
Revises: 0045
"""

from alembic import op

revision = "0046"
down_revision = "0045"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"
KINDS = "'book', 'article', 'podcast', 'video', 'other'"

RECOMMENDATIONS = f"""
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    kind text NOT NULL,
    title text NOT NULL,
    creator text NOT NULL,
    reason text NOT NULL,
    cited_node_ids jsonb NOT NULL,
    state text NOT NULL DEFAULT 'new',
    run_id uuid NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    library_item_id uuid REFERENCES library_items(id) ON DELETE SET NULL,
    decided_at timestamptz,
    CONSTRAINT ck_recommendations_kind CHECK (kind IN ({KINDS})),
    CONSTRAINT ck_recommendations_state CHECK (state IN ('new', 'saved', 'dismissed')),
    CONSTRAINT ck_recommendations_title CHECK (btrim(title) <> '' AND btrim(creator) <> ''),
    CONSTRAINT ck_recommendations_cited CHECK (
        jsonb_typeof(cited_node_ids) = 'array' AND jsonb_array_length(cited_node_ids) > 0)"""


def upgrade() -> None:
    op.execute(f"CREATE TABLE recommendations ({RECOMMENDATIONS}\n)")
    op.execute("ALTER TABLE recommendations ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY recommendations_owner ON recommendations "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON recommendations TO {APP_ROLE}")
    op.execute("CREATE INDEX ix_recommendations_run ON recommendations (run_id)")


def downgrade() -> None:
    op.execute("DROP TABLE recommendations")
