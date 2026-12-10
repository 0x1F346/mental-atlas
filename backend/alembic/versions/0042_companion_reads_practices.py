"""Ljós may read the practices (M24-T5, plan v2 section 9.7).

"A practice that keeps helping can be linked to a Behaviour of kind `coping_tool`
already in the atlas. Ljós can then suggest it by name." To name it he must be able to
read it. The companion role gets SELECT on `practices` and nothing else: it cannot
write one, and it is given nothing on `practice_sessions`, so he never learns whether
or how often a practice was done (rule 17).

Revision ID: 0042
Revises: 0041
"""

from alembic import op

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None

COMPANION_ROLE = "atlas_companion"


def upgrade() -> None:
    op.execute(f"GRANT SELECT ON practices TO {COMPANION_ROLE}")


def downgrade() -> None:
    op.execute(f"REVOKE SELECT ON practices FROM {COMPANION_ROLE}")
