"""The brief before a session, kept on its appointment (M20-T4; plan v2 section 9.4).

`brief_insight_id` is what the worker built from the atlas; `brief_built_at` says when
it last did, also when it found nothing to say. `brief_text` is the owner's own
version once they have edited it: theirs, and never written by a job.

Revision ID: 0033
Revises: 0032
"""

from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE therapy_appointments
            ADD COLUMN brief_insight_id uuid REFERENCES insights(id) ON DELETE SET NULL,
            ADD COLUMN brief_built_at timestamptz,
            ADD COLUMN brief_text text,
            ADD COLUMN brief_edited_at timestamptz,
            ADD CONSTRAINT ck_therapy_appointments_brief_text
                CHECK ((brief_text IS NULL) = (brief_edited_at IS NULL))
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE therapy_appointments
            DROP CONSTRAINT ck_therapy_appointments_brief_text,
            DROP COLUMN brief_edited_at,
            DROP COLUMN brief_text,
            DROP COLUMN brief_built_at,
            DROP COLUMN brief_insight_id
        """
    )
