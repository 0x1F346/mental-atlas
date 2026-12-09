"""Vocabulary version 6: the source kind `test_data` (M16-T3, D-055, D-059).

Uploaded test data was stored with the kind `archive` and a `metadata.test_data` flag
(D-020). It gets its own kind, so that `archive` means only what an importer brought
in. Existing test-data sources are moved to the new kind and lose the flag; nothing
else about them changes. A review setting the owner chose for `archive` is copied to
`test_data`, so that test data keeps behaving as it did.

Revision ID: 0027
Revises: 0026
"""

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None

# Written out rather than imported from the generated constraints, so this migration
# keeps meaning the same thing after later vocabulary versions.
KINDS_V5 = "'therapy_session', 'voice_note', 'journal', 'archive', 'chat', 'check_in'"
KINDS_V6 = KINDS_V5 + ", 'test_data'"


def _kinds(kinds: str) -> None:
    op.execute("ALTER TABLE sources DROP CONSTRAINT ck_sources_kind")
    op.execute(f"ALTER TABLE sources ADD CONSTRAINT ck_sources_kind CHECK (kind IN ({kinds}))")


def upgrade() -> None:
    _kinds(KINDS_V6)
    op.execute(
        "UPDATE sources SET kind = 'test_data', metadata = metadata - 'test_data' "
        "WHERE kind = 'archive' AND metadata->>'test_data' = 'true'"
    )
    op.execute(
        "UPDATE user_settings "
        "SET review_modes = review_modes || "
        "jsonb_build_object('test_data', review_modes->'archive') "
        "WHERE review_modes ? 'archive' AND NOT review_modes ? 'test_data'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE sources SET kind = 'archive', "
        "metadata = metadata || '{\"test_data\": true}'::jsonb WHERE kind = 'test_data'"
    )
    op.execute("UPDATE user_settings SET review_modes = review_modes - 'test_data'")
    _kinds(KINDS_V5)
