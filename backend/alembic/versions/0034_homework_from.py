"""Where a proposed homework item came from in the transcript (M20-T5).

A proposal from something the therapist suggested rests on the therapist's own words:
the transcript line and the place of those words in it. The words themselves are not
copied here; they are read from the line when the item is shown, and go when it goes.

Revision ID: 0034
Revises: 0033
"""

from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE homework_items
            ADD COLUMN from_segment_id uuid REFERENCES segments(id) ON DELETE SET NULL,
            ADD COLUMN from_quote_start integer,
            ADD COLUMN from_quote_end integer,
            ADD CONSTRAINT ck_homework_items_quote CHECK (
                (from_quote_start IS NULL) = (from_quote_end IS NULL)
                AND (from_quote_start IS NULL
                     OR (from_quote_start >= 0 AND from_quote_end > from_quote_start)))
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE homework_items
            DROP CONSTRAINT ck_homework_items_quote,
            DROP COLUMN from_quote_end,
            DROP COLUMN from_quote_start,
            DROP COLUMN from_segment_id
        """
    )
