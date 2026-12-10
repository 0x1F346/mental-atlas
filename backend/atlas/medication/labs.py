"""Lab results the owner chose to keep (plan v2 section 9.6).

A result is text, as typed: a name, a value, a unit, the range the lab printed. A
file can be attached. Nothing reads a value: it is not compared with its range, not
flagged and not charted.
"""

import datetime
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.ids import new_id
from atlas.db.models import LabResult
from atlas.medication.errors import MedicationError
from atlas.providers.base import BlobStore

MAX_FIELD_CHARS = 200
MAX_FILE_BYTES = 20_000_000
FILE_TYPES = frozenset({"application/pdf", "image/jpeg", "image/png", "image/webp"})


def file_key(user_id: uuid.UUID, result_id: uuid.UUID) -> str:
    return f"labs/{user_id}/{result_id}/file"


def _field(text: str, code: str) -> str:
    if len(text) > MAX_FIELD_CHARS:
        raise MedicationError(code, f"Keep it under {MAX_FIELD_CHARS} characters.")
    return text.strip()


def get(session: Session, result_id: uuid.UUID) -> LabResult:
    row = session.get(LabResult, result_id)
    if row is None:
        raise MedicationError("lab_result_not_found", "No such result.", status=404)
    return row


def create(
    session: Session,
    user_id: uuid.UUID,
    *,
    at: datetime.datetime,
    name: str,
    value: str = "",
    unit: str = "",
    range_text: str = "",
    content_type: str | None = None,
) -> LabResult:
    """A result as typed. With a content type, a place for its file is named; the
    file itself is sent to storage by the browser afterwards."""
    if at.tzinfo is None:
        raise MedicationError("time_needs_zone", "Give the time with its time zone.")
    cleaned = _field(name, "name_too_long")
    if not cleaned:
        raise MedicationError("name_missing", "Say what was measured.")
    mime = (content_type or "").split(";")[0].strip().lower() or None
    if mime is not None and mime not in FILE_TYPES:
        raise MedicationError(
            "unsupported_media_type", "Attach a PDF or a JPEG, PNG or WebP image.", status=415
        )
    result_id = new_id()
    row = LabResult(
        id=result_id,
        user_id=user_id,
        at=at,
        name=cleaned,
        value=_field(value, "value_too_long"),
        unit=_field(unit, "unit_too_long"),
        range_text=_field(range_text, "range_too_long"),
        file_key=file_key(user_id, result_id) if mime is not None else None,
        file_mime=mime,
    )
    session.add(row)
    session.flush()
    return row


def has_file(row: LabResult, blobs: BlobStore) -> bool:
    """Whether the attached file arrived. One that is too large is removed."""
    if row.file_key is None:
        return False
    info = blobs.head(row.file_key)
    if info is None:
        return False
    if info.bytes > MAX_FILE_BYTES:
        blobs.delete(row.file_key)
        return False
    return True


def remove(session: Session, row: LabResult, blobs: BlobStore) -> None:
    key = row.file_key
    session.delete(row)
    session.flush()
    if key is not None:
        blobs.delete(key)


def listing(session: Session) -> list[LabResult]:
    """Every result, latest first."""
    return list(session.scalars(select(LabResult).order_by(LabResult.at.desc(), LabResult.id)))
