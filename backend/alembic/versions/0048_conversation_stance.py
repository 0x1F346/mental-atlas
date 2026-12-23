"""A conversation's stance (M29-T1; plan v2 section 8, v1 phase 4).

"Coach and challenger ... extra persona files chosen per conversation. Retrieval and
the guardrails do not change." A conversation is a mirror unless the owner picks
another stance for it.

Revision ID: 0048
Revises: 0047
"""

from alembic import op

revision = "0048"
down_revision = "0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE conversations ADD COLUMN stance text NOT NULL DEFAULT 'mirror' "
        "CONSTRAINT ck_conversations_stance CHECK (stance IN ('mirror', 'coach', 'challenger'))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE conversations DROP COLUMN stance")
