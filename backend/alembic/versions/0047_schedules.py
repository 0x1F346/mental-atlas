"""Schedules (M28-T1; plan v2 sections 5, 6B and 11).

"A `schedules` table read by the existing worker. No cron service." Each row is one
kind of job for one owner, with a cron line in UTC and the next time it is due.

The worker serves every owner, and row-level security lets a session see one owner's
rows. `atlas_due_schedules` is the one way across: it returns the ids of schedules
that are due and whose they are, and nothing else. The worker then opens each owner's
own session to queue the job. It is the same arrangement as `atlas_claim_job`.

`user_settings.reviews_seen_at` is when the owner last opened their reviews; home
offers a review made since then. It is never shown.

Revision ID: 0047
Revises: 0046
"""

from alembic import op

revision = "0047"
down_revision = "0046"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"

SCHEDULES = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    job_kind text NOT NULL,
    cron text NOT NULL,
    next_run_at timestamptz NOT NULL,
    last_run_at timestamptz,
    enabled boolean NOT NULL DEFAULT true,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_schedules_kind
        CHECK (job_kind IN ('weekly_review', 'monthly_review', 'backup')),
    CONSTRAINT ck_schedules_cron CHECK (btrim(cron) <> '' AND length(cron) <= 100),
    CONSTRAINT uq_schedules_kind UNIQUE (user_id, job_kind)"""


def upgrade() -> None:
    op.execute(f"CREATE TABLE schedules ({SCHEDULES}\n)")
    op.execute("ALTER TABLE schedules ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY schedules_owner ON schedules "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON schedules TO {APP_ROLE}")
    op.execute("CREATE INDEX ix_schedules_due ON schedules (next_run_at) WHERE enabled")
    op.execute(
        f"""
        CREATE FUNCTION atlas_due_schedules(p_limit integer)
        RETURNS TABLE (schedule_id uuid, user_id uuid)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
            SELECT s.id, s.user_id FROM schedules s
            WHERE s.enabled AND s.next_run_at <= now()
            ORDER BY s.next_run_at, s.id
            LIMIT p_limit
        $$;
        REVOKE ALL ON FUNCTION atlas_due_schedules(integer) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION atlas_due_schedules(integer) TO {APP_ROLE};
        """
    )
    op.execute("ALTER TABLE user_settings ADD COLUMN reviews_seen_at timestamptz")


def downgrade() -> None:
    op.execute("ALTER TABLE user_settings DROP COLUMN reviews_seen_at")
    op.execute("DROP FUNCTION atlas_due_schedules(integer)")
    op.execute("DROP TABLE schedules")
