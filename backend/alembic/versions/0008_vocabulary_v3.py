"""Vocabulary version 3: labels the owner sets (D-075, D-079).

`vital_status` and `time_status` on a person, `time_status` on a group, a situation
and a role, `category` on a goal. All of them live in `nodes.attributes`, which is
JSON checked in code against the generated models, so no table, column or check
constraint changes. This revision marks the point where version 3 begins.

Revision ID: 0008
Revises: 0007
"""

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

OWNER_FIELDS = ("vital_status", "time_status", "category")


def upgrade() -> None:
    pass


def downgrade() -> None:
    # Version 2 does not know these fields, and its models reject unknown ones.
    from alembic import op

    for name in OWNER_FIELDS:
        op.execute(
            f"UPDATE nodes SET attributes = attributes - '{name}' WHERE attributes ? '{name}'"
        )
