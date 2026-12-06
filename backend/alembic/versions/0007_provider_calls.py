"""Provider calls: what each call to an outside provider used, so a run's cost can be shown.

Counts only. Rows are written apart from the stage's own transaction, so a failed
attempt keeps them.

Revision ID: 0007
Revises: 0006
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE provider_calls (
            id uuid PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at timestamptz NOT NULL DEFAULT now(),
            source_id uuid REFERENCES sources(id) ON DELETE CASCADE,
            run_id uuid REFERENCES runs(id) ON DELETE SET NULL,
            provider text NOT NULL,
            model text NOT NULL,
            purpose text NOT NULL,
            input_tokens bigint NOT NULL DEFAULT 0,
            output_tokens bigint NOT NULL DEFAULT 0,
            cache_read_tokens bigint NOT NULL DEFAULT 0,
            cache_write_tokens bigint NOT NULL DEFAULT 0,
            audio_ms bigint NOT NULL DEFAULT 0,
            key_terms boolean NOT NULL DEFAULT false
        )
        """
    )
    op.execute("ALTER TABLE provider_calls ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY provider_calls_owner ON provider_calls "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute("CREATE INDEX ix_provider_calls_source ON provider_calls (source_id, run_id)")
    op.execute(f"GRANT SELECT, INSERT, DELETE ON provider_calls TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP TABLE provider_calls")
