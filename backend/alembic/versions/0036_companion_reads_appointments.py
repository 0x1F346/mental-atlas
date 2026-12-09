"""Ljós may read when the next appointment is (M20-T7; plan v2 section 8.7).

"Points outward: when the owner has a therapy appointment within a week, relevant
replies may suggest bringing the topic there." His role gets SELECT on
`therapy_appointments` and nothing else: he can never add, change or remove one, and
the row-level policy still shows him only the owner's own.

Revision ID: 0036
Revises: 0035
"""

from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None

COMPANION_ROLE = "atlas_companion"


def upgrade() -> None:
    op.execute(f"GRANT SELECT ON therapy_appointments TO {COMPANION_ROLE}")


def downgrade() -> None:
    op.execute(f"REVOKE SELECT ON therapy_appointments FROM {COMPANION_ROLE}")
