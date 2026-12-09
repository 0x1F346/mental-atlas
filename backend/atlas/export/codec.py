"""Rows to JSON and back, by column type. A value comes back as it went in."""

import datetime
import decimal
import uuid
from typing import Any

from sqlalchemy import Column, Date, DateTime, null
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PgUUID


def encode(value: Any) -> Any:
    """A column value as something JSON can hold."""
    if value is None or isinstance(value, bool | int | float | str | dict):
        return value
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime.datetime | datetime.date):
        return value.isoformat()
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, list | tuple):
        return [encode(item) for item in value]
    if hasattr(value, "tolist"):
        # An embedding: a vector of 32-bit floats, each exact as a JSON number.
        return value.tolist()
    raise TypeError(type(value).__name__)


def decode(column: Column[Any], value: Any) -> Any:
    """The value to insert for one column of one archived row."""
    kind = column.type
    if value is None:
        # In a JSON column a bare None would be stored as the JSON value null, which is
        # not what was there: an empty column was.
        return null() if isinstance(kind, JSONB) else None
    if isinstance(kind, PgUUID):
        return uuid.UUID(value)
    if isinstance(kind, DateTime):
        return datetime.datetime.fromisoformat(value)
    if isinstance(kind, Date):
        return datetime.date.fromisoformat(value)
    if isinstance(kind, ARRAY) and isinstance(kind.item_type, PgUUID):
        return [uuid.UUID(item) for item in value]
    # Text, numbers, flags, lists of text, JSON and embeddings go in as they are.
    return value
