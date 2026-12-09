"""Things to bring to therapy (M20-T6; plan v2 section 9.4).

A flag is the owner's own mark on something they want to bring up with their
therapist: a concept, a relationship, a statement, a pattern, tension or blind spot,
or one line of a summary. It points at the thing and copies none of it, so a flag on
something the owner later deletes shows nothing of it.

The companion's role gets no grant.

Revision ID: 0035
Revises: 0034
"""

from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"

FLAGS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    target_kind text NOT NULL,
    target_id uuid NOT NULL,
    part integer,
    note text NOT NULL DEFAULT '',
    resolved_at timestamptz,
    CONSTRAINT ck_therapy_flags_kind
        CHECK (target_kind IN ('node', 'edge', 'statement', 'derived', 'insight')),
    CONSTRAINT ck_therapy_flags_part
        CHECK ((target_kind = 'insight') = (part IS NOT NULL) AND (part IS NULL OR part >= 0))"""


def upgrade() -> None:
    op.execute(f"CREATE TABLE therapy_flags ({FLAGS}\n)")
    op.execute("ALTER TABLE therapy_flags ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY therapy_flags_owner ON therapy_flags "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON therapy_flags TO {APP_ROLE}")
    # One open flag on one thing.
    op.execute(
        "CREATE UNIQUE INDEX uq_therapy_flags_open ON therapy_flags "
        "(user_id, target_kind, target_id, COALESCE(part, -1)) WHERE resolved_at IS NULL"
    )


def downgrade() -> None:
    op.execute("DROP TABLE therapy_flags")
