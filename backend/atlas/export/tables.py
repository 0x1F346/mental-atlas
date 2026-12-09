"""Which tables, columns and files a full export holds.

Every table is exported unless it is named in `NOT_EXPORTED`, so a table added by a
later milestone is in the archive without anyone remembering to add it. The tests
fail when a column that names a file is not classified here.
"""

from functools import lru_cache
from typing import Any

from sqlalchemy import Table
from sqlalchemy.orm import InstrumentedAttribute, Mapper

from atlas.db.models import Base

# Tables left out of the archive, and why.
NOT_EXPORTED: dict[str, str] = {
    "sessions": "sign-in state: of no use in another instance",
    "jobs": "the queue: unfinished work, which a restore must not start again",
}

# Columns left out of the archive, and why.
LEFT_OUT_COLUMNS: dict[str, dict[str, str]] = {
    "users": {"password_hash": "a credential: the instance restored into keeps its own"},
}

# Columns that name a file in object storage. Their files travel with the archive.
FILE_KEYS: dict[str, tuple[str, ...]] = {
    "media_files": ("storage_key",),
    "transcripts": ("raw_response_key",),
    "journal_entries": ("page_key",),
}

# Columns named like a file key that are not carried, and why.
NOT_FILES: dict[str, str] = {
    "exports.file_key": "an earlier archive is not carried inside a later one",
    "question_candidates.topic_key": "not a file: the key of a topic",
    "review_decisions.item_key": "not a file: the key of a proposed item",
}

# Columns that point at a row of their own table. They are filled in after the rows are.
SELF_REFERENCES: dict[str, tuple[str, ...]] = {
    "nodes": ("merged_into_id",),
    "review_decisions": ("carried_from",),
}


def exported_tables() -> list[Table]:
    """Every exported table, in an order in which each can be inserted after the last."""
    return [table for table in Base.metadata.sorted_tables if table.name not in NOT_EXPORTED]


@lru_cache
def _mappers() -> dict[str, Mapper[Any]]:
    return {mapper.local_table.name: mapper for mapper in Base.registry.mappers}  # type: ignore[attr-defined]


def model_of(table: Table) -> type[Any]:
    return _mappers()[table.name].class_


def exported_columns(table: Table) -> list[tuple[str, InstrumentedAttribute[Any]]]:
    """The columns of a table that are written, as (column name, mapped attribute)."""
    mapper = _mappers()[table.name]
    left_out = LEFT_OUT_COLUMNS.get(table.name, {})
    return [
        (column.name, mapper.get_property_by_column(column).class_attribute)
        for column in table.columns
        if column.name not in left_out
    ]
