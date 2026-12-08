"""Playback and its verdicts (M12-T3, plan v2 sections 6 and 8.5).

`statement_reviews` holds the owner's verdict on one statement, from a playback in
conversation or from "What Ljós noted". The worker and the application write it; the
companion role only reads it. A note gains its kind, the verdict the owner gave when it
was read back, the turn that read it back and the turn that answered. A turn of Ljós
records the kind of question it asked. Code holds the limits on both from these.

Revision ID: 0018
Revises: 0017
"""

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"
COMPANION_ROLE = "atlas_companion"


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE statement_reviews (
            id uuid PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at timestamptz NOT NULL DEFAULT now(),
            statement_id uuid NOT NULL REFERENCES statements(id) ON DELETE CASCADE,
            verdict text NOT NULL,
            correction_turn_id uuid REFERENCES conversation_turns(id) ON DELETE SET NULL,
            origin text NOT NULL,
            CONSTRAINT ck_statement_reviews_verdict
                CHECK (verdict IN ('confirmed', 'wrong', 'removed')),
            CONSTRAINT ck_statement_reviews_origin CHECK (origin IN ('playback', 'noted'))
        )
        """
    )
    op.execute("ALTER TABLE statement_reviews ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY statement_reviews_owner ON statement_reviews "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON statement_reviews TO {APP_ROLE}")
    op.execute(f"GRANT SELECT ON statement_reviews TO {COMPANION_ROLE}")
    op.execute("CREATE INDEX ix_statement_reviews_statement ON statement_reviews (statement_id)")

    op.execute(
        """
        ALTER TABLE companion_notes
            ADD COLUMN kind text,
            ADD COLUMN verdict text,
            ADD COLUMN verdict_turn_id uuid REFERENCES conversation_turns(id) ON DELETE SET NULL,
            ADD COLUMN played_back_turn_id uuid
                REFERENCES conversation_turns(id) ON DELETE SET NULL,
            ADD CONSTRAINT ck_companion_notes_kind
                CHECK (kind IS NULL OR kind IN ('belief', 'feeling', 'sensitive', 'other')),
            ADD CONSTRAINT ck_companion_notes_verdict
                CHECK (verdict IS NULL OR verdict IN ('confirmed', 'wrong'))
        """
    )
    op.execute(
        """
        ALTER TABLE conversation_turns
            ADD COLUMN question text,
            ADD CONSTRAINT ck_conversation_turns_question
                CHECK (question IS NULL OR question IN ('follow', 'new_topic'))
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE conversation_turns DROP COLUMN question")
    op.execute(
        "ALTER TABLE companion_notes DROP COLUMN played_back_turn_id, "
        "DROP COLUMN verdict_turn_id, DROP COLUMN verdict, DROP COLUMN kind"
    )
    op.execute("DROP TABLE statement_reviews")
