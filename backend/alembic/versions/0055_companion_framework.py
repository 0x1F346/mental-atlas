"""The way of understanding people that Ljós leans on (D-152).

`user_settings.companion_framework`: none until the owner picks one in Settings. Ljós's
role has been able to read this table, and not write it, since 0014.

Revision ID: 0055
Revises: 0054
"""

from alembic import op

revision = "0055"
down_revision = "0054"
branch_labels = None
depends_on = None

FRAMEWORKS = "'none', 'psychodynamic', 'cbt', 'ifs', 'person_centred', 'act'"


def upgrade() -> None:
    op.execute(
        "ALTER TABLE user_settings ADD COLUMN companion_framework text NOT NULL DEFAULT 'none' "
        "CONSTRAINT ck_user_settings_companion_framework "
        f"CHECK (companion_framework IN ({FRAMEWORKS}))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE user_settings DROP COLUMN companion_framework")
