"""The curiosity queue (M15-T2, plan v2 sections 6 and 8.5).

`question_candidates` holds what Ljós may ask about: parts of the owner's life the
atlas knows little about, each with a tier. It is derived: the worker writes it again
from the graph after every commit and every change the owner makes. The companion role
may read it and mark a candidate as asked; it cannot add or remove one.

Revision ID: 0024
Revises: 0023
"""

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"
COMPANION_ROLE = "atlas_companion"

# Written out rather than imported from the vocabulary, so this migration keeps meaning
# the same thing after later vocabulary versions.
AREAS = "'love', 'family', 'friendships', 'work', 'body_health', 'self'"

QUESTION_CANDIDATES = f"""
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    life_area text NOT NULL,
    topic_key text NOT NULL,
    tier smallint NOT NULL,
    reason text NOT NULL,
    state text NOT NULL DEFAULT 'open',
    rank integer NOT NULL DEFAULT 0,
    asked_at timestamptz,
    asked_turn_id uuid REFERENCES conversation_turns(id) ON DELETE SET NULL,
    run_id uuid REFERENCES runs(id) ON DELETE SET NULL,
    CONSTRAINT ck_question_candidates_life_area CHECK (life_area IN ({AREAS})),
    CONSTRAINT ck_question_candidates_tier CHECK (tier BETWEEN 1 AND 3),
    CONSTRAINT ck_question_candidates_state CHECK (state IN ('open', 'asked')),
    CONSTRAINT ck_question_candidates_asked CHECK ((state = 'asked') = (asked_at IS NOT NULL))"""


def upgrade() -> None:
    op.execute(f"CREATE TABLE question_candidates ({QUESTION_CANDIDATES}\n)")
    op.execute("ALTER TABLE question_candidates ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY question_candidates_owner ON question_candidates "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON question_candidates TO {APP_ROLE}")
    op.execute(f"GRANT SELECT, UPDATE ON question_candidates TO {COMPANION_ROLE}")
    # One open candidate for a topic at a time; those asked are kept beside it.
    op.execute(
        "CREATE UNIQUE INDEX uq_question_candidates_open ON question_candidates "
        "(user_id, topic_key) WHERE state = 'open'"
    )


def downgrade() -> None:
    op.execute("DROP TABLE question_candidates")
