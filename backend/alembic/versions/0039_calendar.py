"""The owner's own calendar, read-only (M23-T3; plan v2 sections 6B and 9.11, D-040).

`calendar_feeds` is an address the owner gave of a calendar of theirs.
`calendar_items` is what was last read from it. The app only reads: nothing is ever
written back to a calendar. Every fetch replaces the feed's items.

A feed's address is a secret of the owner's (a private calendar link carries its own
key) and an item's title is content. The companion's role gets no grant on either.

Revision ID: 0039
Revises: 0038
"""

from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"

FEEDS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    url text NOT NULL,
    name text NOT NULL DEFAULT '',
    status text NOT NULL DEFAULT 'waiting',
    error text,
    last_fetched_at timestamptz,
    CONSTRAINT ck_calendar_feeds_url CHECK (url ~ '^https://'),
    CONSTRAINT ck_calendar_feeds_status CHECK (status IN ('waiting', 'ok', 'failed'))"""

ITEMS = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    feed_id uuid NOT NULL REFERENCES calendar_feeds(id) ON DELETE CASCADE,
    uid text NOT NULL DEFAULT '',
    starts_at timestamptz NOT NULL,
    ends_at timestamptz,
    all_day boolean NOT NULL DEFAULT false,
    title text NOT NULL DEFAULT ''"""


def _secure(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_owner ON {table} "
        "USING (user_id = atlas_current_user_id()) "
        "WITH CHECK (user_id = atlas_current_user_id())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO {APP_ROLE}")


def upgrade() -> None:
    op.execute(f"CREATE TABLE calendar_feeds ({FEEDS}\n)")
    _secure("calendar_feeds")
    op.execute(f"CREATE TABLE calendar_items ({ITEMS}\n)")
    _secure("calendar_items")
    op.execute("CREATE INDEX ix_calendar_items_starts ON calendar_items (user_id, starts_at)")


def downgrade() -> None:
    op.execute("DROP TABLE calendar_items")
    op.execute("DROP TABLE calendar_feeds")
