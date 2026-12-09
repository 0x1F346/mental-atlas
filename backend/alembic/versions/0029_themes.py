"""Themes (M17-T2; plan v1 under "Later phases" and "The map").

A theme is a cluster of concepts inside one life area, found by an analysis job and
named by a model. It is derived: each run of the job writes the themes again, and a
theme that overlaps an earlier one by half or more keeps that one's id, name and
colour. `theme_members` holds what a theme cites: the concepts in it.

Both tables hang from the run that wrote them, so nothing outlives its run.

Revision ID: 0029
Revises: 0028
"""

from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"

THEMES = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    life_area text NOT NULL,
    name text NOT NULL,
    name_source text NOT NULL,
    colour smallint NOT NULL,
    status text NOT NULL DEFAULT 'hypothesis',
    run_id uuid NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_themes_life_area
        CHECK (life_area IN ('love', 'family', 'friendships', 'work', 'body_health', 'self')),
    CONSTRAINT ck_themes_name_source CHECK (name_source IN ('model', 'code')),
    CONSTRAINT ck_themes_status CHECK (status IN ('observed', 'hypothesis')),
    CONSTRAINT ck_themes_colour CHECK (colour >= 0)"""

THEME_MEMBERS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    theme_id uuid NOT NULL REFERENCES themes(id) ON DELETE CASCADE,
    node_id uuid NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    run_id uuid NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    CONSTRAINT uq_theme_members_node UNIQUE (theme_id, node_id)"""


def upgrade() -> None:
    for table, columns in (("themes", THEMES), ("theme_members", THEME_MEMBERS)):
        op.execute(f"CREATE TABLE {table} ({columns}\n)")
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_owner ON {table} "
            "USING (user_id = atlas_current_user_id()) "
            "WITH CHECK (user_id = atlas_current_user_id())"
        )
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO {APP_ROLE}")
    op.execute("CREATE INDEX ix_theme_members_theme ON theme_members (theme_id)")
    op.execute("CREATE INDEX ix_theme_members_node ON theme_members (node_id)")


def downgrade() -> None:
    op.execute("DROP TABLE theme_members")
    op.execute("DROP TABLE themes")
