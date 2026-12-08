"""A photographed page as a journal entry (M14-T4, plan v2 section 9.3).

The image is kept beside the draft while the owner checks what was read from it.
`read_text` holds the reading as it came, apart from `body`, which the owner corrects.
When the entry is done the image becomes a media file of its source, with the role
`page`, so that deleting the source deletes the image as well.

Revision ID: 0023
Revises: 0022
"""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """ALTER TABLE journal_entries
        ADD COLUMN page_key text,
        ADD COLUMN page_mime text,
        ADD COLUMN read_status text,
        ADD COLUMN read_error text,
        ADD COLUMN read_text text,
        ADD COLUMN read_model text,
        ADD COLUMN read_prompt_version text,
        ADD CONSTRAINT ck_journal_entries_read_status
            CHECK (read_status IN ('waiting', 'reading', 'read', 'failed')),
        ADD CONSTRAINT ck_journal_entries_page
            CHECK ((way = 'page') = (page_key IS NOT NULL)
                AND (page_key IS NULL) = (read_status IS NULL))"""
    )
    op.execute("ALTER TABLE media_files DROP CONSTRAINT ck_media_files_role")
    op.execute(
        "ALTER TABLE media_files ADD CONSTRAINT ck_media_files_role "
        "CHECK (role IN ('original', 'audio', 'page'))"
    )


def downgrade() -> None:
    op.execute("DELETE FROM media_files WHERE role = 'page'")
    op.execute("ALTER TABLE media_files DROP CONSTRAINT ck_media_files_role")
    op.execute(
        "ALTER TABLE media_files ADD CONSTRAINT ck_media_files_role "
        "CHECK (role IN ('original', 'audio'))"
    )
    op.execute(
        """ALTER TABLE journal_entries
        DROP CONSTRAINT ck_journal_entries_page,
        DROP CONSTRAINT ck_journal_entries_read_status,
        DROP COLUMN read_prompt_version,
        DROP COLUMN read_model,
        DROP COLUMN read_text,
        DROP COLUMN read_error,
        DROP COLUMN read_status,
        DROP COLUMN page_mime,
        DROP COLUMN page_key"""
    )
