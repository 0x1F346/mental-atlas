"""Conversations with Ljós, and the role the companion works under (M8, plan v2 section 6).

`conversations`, `conversation_turns` and `companion_state`, each with its row-level
security policy. The role `atlas_companion` may read what the application reads and
write only the companion's own tables: a companion request switches to it for its
transaction, so it cannot write layers 2 to 4 whatever its code does (rule 12).

Revision ID: 0014
Revises: 0013
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

APP_ROLE = "atlas_app"
COMPANION_ROLE = "atlas_companion"

COMMON = """
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now()"""

STATES = "'listening', 'curious', 'playful', 'quiet'"

TABLES: dict[str, str] = {
    # One per sitting. `state` is Ljós's state; `summary` is derived (M11).
    "conversations": COMMON
    + f""",
    source_id uuid REFERENCES sources(id) ON DELETE SET NULL,
    started_at timestamptz NOT NULL DEFAULT now(),
    ended_at timestamptz,
    state text NOT NULL DEFAULT 'listening',
    opened_from text,
    summary text,
    summary_run_id uuid REFERENCES runs(id) ON DELETE SET NULL,
    CONSTRAINT ck_conversations_state CHECK (state IN ({STATES}))""",
    # Owner turns point at their segment once they have one (M10). Ljós's never do.
    "conversation_turns": COMMON
    + """,
    conversation_id uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    idx integer NOT NULL,
    role text NOT NULL,
    text text NOT NULL,
    input_mode text,
    segment_id uuid REFERENCES segments(id) ON DELETE SET NULL,
    cited jsonb NOT NULL DEFAULT '[]',
    safety_class text,
    model text,
    prompt_version text,
    CONSTRAINT ck_conversation_turns_role CHECK (role IN ('owner', 'ljos')),
    CONSTRAINT ck_conversation_turns_input_mode CHECK (
        input_mode IS NULL OR input_mode IN ('typed', 'spoken')),
    CONSTRAINT ck_conversation_turns_safety_class CHECK (
        safety_class IS NULL OR safety_class IN ('none', 'low', 'distress', 'crisis')),
    CONSTRAINT ck_conversation_turns_ljos_has_no_segment CHECK (
        role = 'owner' OR segment_id IS NULL),
    CONSTRAINT uq_conversation_turns_idx UNIQUE (conversation_id, idx)""",
    # One row per user.
    "companion_state": COMMON
    + """,
    onboarding_stage text NOT NULL DEFAULT 'new',
    last_seen_at timestamptz,
    last_conversation_id uuid REFERENCES conversations(id) ON DELETE SET NULL,
    sensitive_tiers_opened boolean NOT NULL DEFAULT false,
    CONSTRAINT uq_companion_state_user UNIQUE (user_id)""",
}

INDEXES = [
    "CREATE INDEX ix_conversations_user_started ON conversations (user_id, started_at DESC)",
]

# What a companion request may write. Everything else it can only read.
COMPANION_WRITES = ("conversations", "conversation_turns", "companion_state", "provider_calls")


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
    for statement in INDEXES:
        op.execute(statement)

    # Roles belong to the whole server, so another database may have made it already.
    op.execute(
        f"""DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{COMPANION_ROLE}') THEN
                CREATE ROLE {COMPANION_ROLE} NOLOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT;
            END IF;
        END $$"""
    )
    op.execute(f"GRANT {COMPANION_ROLE} TO {APP_ROLE}")
    op.execute(f"GRANT USAGE ON SCHEMA public TO {COMPANION_ROLE}")
    op.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {COMPANION_ROLE}")
    for table in COMPANION_WRITES:
        op.execute(f"GRANT INSERT, UPDATE ON {table} TO {COMPANION_ROLE}")


def downgrade() -> None:
    op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {COMPANION_ROLE}")
    op.execute(f"REVOKE USAGE ON SCHEMA public FROM {COMPANION_ROLE}")
    for name in reversed(list(TABLES)):
        op.execute(f"DROP TABLE {name}")
