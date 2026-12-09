"""Insights (M20-T3; plan v2 section 6B).

An insight is something written for the owner from the atlas: the summary of a therapy
session, the brief before one, and later the weekly and monthly reviews. Its body is
paragraphs, each with the ids it cites, and `cited` is all of them together. No insight
is stored without citations: the table refuses one.

An insight is derived. The worker writes it under a run and a later run replaces it;
deleting the run deletes the insight. A session's summary goes with its session.

The companion's role gets no grant: nothing of an insight reaches Ljós.

Revision ID: 0032
Revises: 0031
"""

from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"

INSIGHTS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    kind text NOT NULL,
    period_from timestamptz,
    period_to timestamptz,
    body jsonb NOT NULL,
    cited jsonb NOT NULL,
    run_id uuid NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    source_id uuid REFERENCES sources(id) ON DELETE CASCADE,
    CONSTRAINT ck_insights_kind CHECK (kind IN (
        'session_summary', 'session_brief', 'weekly_review', 'monthly_review',
        'pattern_card', 'digest')),
    CONSTRAINT ck_insights_cited
        CHECK (jsonb_typeof(cited) = 'array' AND jsonb_array_length(cited) > 0),
    CONSTRAINT ck_insights_summary_source
        CHECK ((kind = 'session_summary') = (source_id IS NOT NULL))"""


def upgrade() -> None:
    op.execute(f"CREATE TABLE insights ({INSIGHTS}\n)")
    op.execute("ALTER TABLE insights ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY insights_owner ON insights "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON insights TO {APP_ROLE}")
    op.execute("CREATE INDEX ix_insights_kind ON insights (user_id, kind, created_at DESC)")
    # One summary for one session.
    op.execute(
        "CREATE UNIQUE INDEX uq_insights_summary ON insights (source_id) "
        "WHERE kind = 'session_summary'"
    )


def downgrade() -> None:
    op.execute("DROP TABLE insights")
