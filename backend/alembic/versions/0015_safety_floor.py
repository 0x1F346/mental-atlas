"""The safety floor (M9, plan v2 sections 6 and 8.8).

`safety_plan` is the owner's bad-day plan: plain data, written by the owner, read
without any model. `safety_events` holds a class and a time and never what was said.
A turn of Ljós can carry an offer of the plan. The companion role may read the plan
and record an event; it cannot change the plan.

Revision ID: 0015
Revises: 0014
"""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"
COMPANION_ROLE = "atlas_companion"

COMMON = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now()"""

TABLES: dict[str, str] = {
    # One row per user. `sections` holds what helps, what to avoid, people,
    # professionals and crisis lines, all entered by the owner.
    "safety_plan": COMMON
    + """,
    sections jsonb NOT NULL DEFAULT '{}',
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_safety_plan_user UNIQUE (user_id)""",
    "safety_events": COMMON
    + """,
    at timestamptz NOT NULL DEFAULT now(),
    class text NOT NULL,
    conversation_id uuid REFERENCES conversations(id) ON DELETE SET NULL,
    CONSTRAINT ck_safety_events_class CHECK (class IN ('low', 'distress', 'crisis'))""",
}


def upgrade() -> None:
    for name, body in TABLES.items():
        op.execute(f"CREATE TABLE {name} ({body}\n)")
        op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {name}_owner ON {name} "
            "USING (user_id = atlas_current_user_id()) "
            "WITH CHECK (user_id = atlas_current_user_id())"
        )
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {name} TO {APP_ROLE}")
        op.execute(f"GRANT SELECT ON {name} TO {COMPANION_ROLE}")
    op.execute(f"GRANT INSERT ON safety_events TO {COMPANION_ROLE}")
    op.execute("CREATE INDEX ix_safety_events_user_at ON safety_events (user_id, at DESC)")
    op.execute(
        "ALTER TABLE conversation_turns ADD COLUMN offers_plan boolean NOT NULL DEFAULT false"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE conversation_turns DROP COLUMN offers_plan")
    for name in reversed(list(TABLES)):
        op.execute(f"DROP TABLE {name}")
