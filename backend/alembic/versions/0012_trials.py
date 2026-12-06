"""Trials: one source run again with a chosen set of models, without touching the atlas
(M6F-T13, D-083).

`trials` holds the model set and the state of one trial. `runs.trial_id` marks the runs
a trial made; every other read of runs leaves them out. A trial job whose worker keeps
dying fails its trial, not its source.

Revision ID: 0012
Revises: 0011
"""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"

CLAIM = """
CREATE OR REPLACE FUNCTION atlas_claim_job(
    p_worker text, p_lease_seconds integer, p_max_attempts integer
)
RETURNS TABLE (job_id uuid, user_id uuid)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
    {abandon}

    RETURN QUERY
    UPDATE jobs SET status = 'running', locked_at = now(), locked_by = p_worker,
                    attempts = jobs.attempts + 1
    WHERE jobs.id = (
        SELECT j.id FROM jobs j
        WHERE (j.status = 'queued' AND j.run_after <= now())
           OR (j.status = 'running'
               AND j.locked_at < now() - make_interval(secs => p_lease_seconds))
        ORDER BY j.run_after, j.id
        FOR UPDATE SKIP LOCKED
        LIMIT 1
    )
    RETURNING jobs.id, jobs.user_id;
END;
$$;
"""

ABANDONED = """
    WITH abandoned AS (
        UPDATE jobs SET status = 'failed', error = 'lease_expired_too_often',
                        locked_at = NULL, locked_by = NULL
        WHERE jobs.status = 'running'
          AND jobs.locked_at < now() - make_interval(secs => p_lease_seconds)
          AND jobs.attempts >= p_max_attempts
        RETURNING jobs.source_id, jobs.payload
    )"""

WITH_TRIALS = (
    ABANDONED
    + """,
    failed_trials AS (
        UPDATE trials SET status = 'failed', error = 'lease_expired_too_often',
                          finished_at = now()
        WHERE id IN (
            SELECT (payload->>'trial_id')::uuid FROM abandoned WHERE payload ? 'trial_id'
        )
        RETURNING 1
    )
    UPDATE sources SET status = 'failed'
    WHERE id IN (SELECT source_id FROM abandoned WHERE NOT payload ? 'trial_id');"""
)

WITHOUT_TRIALS = (
    ABANDONED
    + """
    UPDATE sources SET status = 'failed' WHERE id IN (SELECT source_id FROM abandoned);"""
)


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE trials (
            id uuid PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at timestamptz NOT NULL DEFAULT now(),
            source_id uuid NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
            label text,
            models jsonb NOT NULL DEFAULT '{}',
            status text NOT NULL DEFAULT 'queued',
            error text,
            started_at timestamptz,
            finished_at timestamptz
        )
        """
    )
    op.execute("ALTER TABLE trials ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY trials_owner ON trials "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute("CREATE INDEX ix_trials_source ON trials (source_id, created_at)")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON trials TO {APP_ROLE}")
    op.execute("ALTER TABLE runs ADD COLUMN trial_id uuid REFERENCES trials(id) ON DELETE CASCADE")
    op.execute("CREATE INDEX ix_runs_trial ON runs (trial_id) WHERE trial_id IS NOT NULL")
    op.execute(CLAIM.format(abandon=WITH_TRIALS))


def downgrade() -> None:
    op.execute(CLAIM.format(abandon=WITHOUT_TRIALS))
    op.execute("DELETE FROM runs WHERE trial_id IS NOT NULL")
    op.execute("ALTER TABLE runs DROP COLUMN trial_id")
    op.execute("DROP TABLE trials")
