"""Questions about one input, for the owner to answer or put away (D-148).

`follow_up_questions`: written by the worker once an input is in the atlas. They go with
the input they are about. An answer is a source of its own and outlives the question's
input; when the answer is deleted the question stays answered.

Revision ID: 0054
Revises: 0053
"""

from alembic import op

revision = "0054"
down_revision = "0053"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"
TABLE = "follow_up_questions"

COLUMNS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    source_id uuid NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    run_id uuid REFERENCES runs(id) ON DELETE SET NULL,
    text text NOT NULL,
    node_ids uuid[] NOT NULL,
    state text NOT NULL DEFAULT 'open',
    closed_at timestamptz,
    dismiss_reason text,
    answer_source_id uuid REFERENCES sources(id) ON DELETE SET NULL,
    CONSTRAINT ck_follow_up_questions_text
        CHECK (btrim(text) <> '' AND length(text) <= 400),
    CONSTRAINT ck_follow_up_questions_node_ids CHECK (cardinality(node_ids) > 0),
    CONSTRAINT ck_follow_up_questions_state CHECK (state IN ('open', 'answered', 'dismissed')),
    CONSTRAINT ck_follow_up_questions_dismiss_reason
        CHECK (dismiss_reason IS NULL OR (state = 'dismissed' AND length(dismiss_reason) <= 300))"""


def upgrade() -> None:
    op.execute(f"CREATE TABLE {TABLE} ({COLUMNS}\n)")
    op.execute(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {TABLE}_owner ON {TABLE} "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"CREATE INDEX ix_{TABLE}_source ON {TABLE} (source_id)")
    op.execute(f"CREATE INDEX ix_{TABLE}_answer ON {TABLE} (answer_source_id)")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {TABLE} TO {APP_ROLE}")


def downgrade() -> None:
    op.execute(f"DROP TABLE {TABLE}")
