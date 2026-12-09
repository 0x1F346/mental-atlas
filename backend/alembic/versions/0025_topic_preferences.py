"""Topic preferences (M15-T3, plan v2 sections 6 and 8.7): "not now", "never", "welcome".

A preference names a life area, one concept, or one topic of the curiosity queue. Code
keeps Ljós from raising what is under "not now" or "never". The owner sets them in
settings; inside a conversation the companion may record a "not now" the owner has just
given, so its role may insert and update a row and never delete one.

Revision ID: 0025
Revises: 0024
"""

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"
COMPANION_ROLE = "atlas_companion"

TOPIC_PREFERENCES = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    scope text NOT NULL,
    target text NOT NULL,
    preference text NOT NULL,
    until timestamptz,
    origin text NOT NULL DEFAULT 'settings',
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_topic_preferences_scope CHECK (scope IN ('life_area', 'node', 'topic_key')),
    CONSTRAINT ck_topic_preferences_preference
        CHECK (preference IN ('not_now', 'never', 'welcome')),
    CONSTRAINT ck_topic_preferences_origin CHECK (origin IN ('settings', 'conversation')),
    CONSTRAINT uq_topic_preferences_target UNIQUE (user_id, scope, target)"""


def upgrade() -> None:
    op.execute(f"CREATE TABLE topic_preferences ({TOPIC_PREFERENCES}\n)")
    op.execute("ALTER TABLE topic_preferences ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY topic_preferences_owner ON topic_preferences "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON topic_preferences TO {APP_ROLE}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON topic_preferences TO {COMPANION_ROLE}")


def downgrade() -> None:
    op.execute("DROP TABLE topic_preferences")
