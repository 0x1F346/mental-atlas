"""Review, edits and soft deletion (plan v2 section 6A).

Soft deletion on statements, nodes, edges and evidence; owner-set fields on nodes;
the review decisions, the append-only edit log, and per-user settings.

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"

# The review classes of section 6A, written out so this migration keeps its meaning.
REASONS = "'wrong_quote', 'wrong_speaker', 'wrong_type', 'over_reach', 'duplicate', 'other'"
SOFT_DELETED = ("statements", "nodes", "edges", "evidence")

COMMON = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now()"""

TABLES: dict[str, str] = {
    # One row per proposed item per review. Rejected items live only here and on the
    # run's stored output. Rows outlive the run they were made on, so a reprocess can
    # carry them forward by fingerprint.
    "review_decisions": COMMON
    + f""",
    source_id uuid NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    run_id uuid NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    item_kind text NOT NULL,
    item_key text NOT NULL,
    fingerprint text NOT NULL,
    verdict text NOT NULL,
    reason text,
    edited_payload jsonb,
    as_new boolean NOT NULL DEFAULT false,
    carried_from uuid REFERENCES review_decisions(id) ON DELETE SET NULL,
    decided_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_review_decisions_item_kind CHECK (item_kind IN ('statement', 'node', 'edge')),
    CONSTRAINT ck_review_decisions_verdict CHECK (verdict IN ('approved', 'edited', 'rejected')),
    CONSTRAINT ck_review_decisions_reason CHECK (reason IS NULL OR reason IN ({REASONS})),
    CONSTRAINT uq_review_decisions UNIQUE (run_id, item_kind, item_key)""",
    # The audit log of every owner edit and delete. Append only: the application role
    # may insert and read, never update. Rows go only with their source or a purge.
    "item_edits": COMMON
    + f""",
    target_kind text NOT NULL,
    target_id uuid NOT NULL,
    source_id uuid REFERENCES sources(id) ON DELETE CASCADE,
    fingerprint text NOT NULL,
    action text NOT NULL,
    before jsonb,
    after jsonb,
    reason text,
    edited_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_item_edits_target_kind CHECK (
        target_kind IN ('statement', 'node', 'edge', 'evidence')),
    CONSTRAINT ck_item_edits_action CHECK (
        action IN ('edit', 'delete', 'restore', 'merge', 'split')),
    CONSTRAINT ck_item_edits_reason CHECK (reason IS NULL OR reason IN ({REASONS}))""",
    "user_settings": COMMON
    + """,
    -- Source kind -> 'always' or 'off'. A kind that is not listed is 'always'.
    review_modes jsonb NOT NULL DEFAULT '{}',
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_user_settings_user UNIQUE (user_id)""",
}

INDEXES = [
    "CREATE INDEX ix_review_decisions_source ON review_decisions (source_id, run_id)",
    "CREATE INDEX ix_review_decisions_fingerprint ON review_decisions (user_id, fingerprint)",
    "CREATE INDEX ix_item_edits_target ON item_edits (target_kind, target_id)",
    "CREATE INDEX ix_item_edits_fingerprint ON item_edits (user_id, fingerprint)",
    "CREATE INDEX ix_item_edits_source ON item_edits (source_id)",
]


def upgrade() -> None:
    for table in SOFT_DELETED:
        op.execute(f"ALTER TABLE {table} ADD COLUMN deleted_at timestamptz")
        op.execute(f"ALTER TABLE {table} ADD COLUMN deleted_reason text")
        op.execute(
            f"ALTER TABLE {table} ADD CONSTRAINT ck_{table}_deleted_reason "
            f"CHECK (deleted_reason IS NULL OR deleted_reason IN ({REASONS}))"
        )
        op.execute(
            f"ALTER TABLE {table} ADD CONSTRAINT ck_{table}_deleted_reason_needs_delete "
            "CHECK (deleted_reason IS NULL OR deleted_at IS NOT NULL)"
        )
        op.execute(
            f"CREATE INDEX ix_{table}_deleted ON {table} (user_id, deleted_at) "
            "WHERE deleted_at IS NOT NULL"
        )

    # Fields the owner set by hand ('name', 'life_area'); a later commit never overwrites them.
    op.execute("ALTER TABLE nodes ADD COLUMN owner_set text[] NOT NULL DEFAULT '{}'")

    # A deleted relationship must not stop the same relationship being recorded again.
    op.execute("DROP INDEX uq_edges_active")
    op.execute(
        "CREATE UNIQUE INDEX uq_edges_active ON edges (user_id, type, from_node_id, to_node_id, "
        "COALESCE(context_event_id, '00000000-0000-0000-0000-000000000000'::uuid)) "
        "WHERE state = 'active' AND deleted_at IS NULL"
    )

    for name, body in TABLES.items():
        op.execute(f"CREATE TABLE {name} ({body}\n)")
        op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {name}_owner ON {name} "
            "USING (user_id = atlas_current_user_id()) "
            "WITH CHECK (user_id = atlas_current_user_id())"
        )
    for statement in INDEXES:
        op.execute(statement)
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON review_decisions TO {APP_ROLE}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON user_settings TO {APP_ROLE}")
    op.execute(f"GRANT SELECT, INSERT, DELETE ON item_edits TO {APP_ROLE}")


def downgrade() -> None:
    for name in reversed(list(TABLES)):
        op.execute(f"DROP TABLE {name}")
    op.execute("DROP INDEX uq_edges_active")
    op.execute(
        "CREATE UNIQUE INDEX uq_edges_active ON edges (user_id, type, from_node_id, to_node_id, "
        "COALESCE(context_event_id, '00000000-0000-0000-0000-000000000000'::uuid)) "
        "WHERE state = 'active'"
    )
    op.execute("ALTER TABLE nodes DROP COLUMN owner_set")
    for table in SOFT_DELETED:
        op.execute(f"DROP INDEX ix_{table}_deleted")
        op.execute(f"ALTER TABLE {table} DROP COLUMN deleted_reason")
        op.execute(f"ALTER TABLE {table} DROP COLUMN deleted_at")
