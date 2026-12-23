"""Chapters of a life (D-121).

`nodes.chapters`: the chapters the owner says a concept belongs to. Empty means the
owner has not said, and its dates decide.
`user_settings`: the year the owner was born and the ages adolescence and adulthood
start at. Without a year no date can be placed in a chapter.

Revision ID: 0050
Revises: 0049
"""

from alembic import op

revision = "0050"
down_revision = "0049"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE nodes ADD COLUMN chapters text[] NOT NULL DEFAULT '{}'")
    op.execute(
        "ALTER TABLE user_settings "
        "ADD COLUMN birth_year integer, "
        "ADD COLUMN adolescence_from integer NOT NULL DEFAULT 13, "
        "ADD COLUMN adulthood_from integer NOT NULL DEFAULT 18, "
        "ADD CONSTRAINT ck_user_settings_birth_year "
        "CHECK (birth_year IS NULL OR birth_year BETWEEN 1900 AND 2100), "
        "ADD CONSTRAINT ck_user_settings_chapter_ages "
        "CHECK (adolescence_from BETWEEN 5 AND 40 AND adulthood_from BETWEEN 5 AND 40 "
        "AND adolescence_from < adulthood_from)"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE user_settings "
        "DROP CONSTRAINT ck_user_settings_chapter_ages, "
        "DROP CONSTRAINT ck_user_settings_birth_year, "
        "DROP COLUMN adulthood_from, DROP COLUMN adolescence_from, DROP COLUMN birth_year"
    )
    op.execute("ALTER TABLE nodes DROP COLUMN chapters")
