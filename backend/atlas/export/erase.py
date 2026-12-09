"""Delete everything (M19-T4; plan v2 section 9.13).

Not a soft delete, and not undoable: every row of the owner's in every table goes,
the record of their edits and the log of their exports included, and every file the
space keeps. What is left is what a new space starts with, and the account itself,
so the owner is still signed in to an empty space.

The files go first. If the work stops half way, rows may name files that are gone,
and running it again finishes it; the other order could leave files nobody can name.

It does not reach copies outside the space: an export already downloaded, the
owner's own backups, earlier versions the bucket keeps for 30 days, or what a
provider has retained.
"""

import uuid
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from atlas.db.models import Base, Export, Job
from atlas.db.seed import add_starting_rows
from atlas.export import restore
from atlas.export.tables import FILE_KEYS, model_of
from atlas.providers.base import BlobStore


def file_keys(session: Session) -> list[str]:
    """Every file the space keeps: what its rows name, and the archives of its exports."""
    keys: set[str] = set()
    for table_name, columns in FILE_KEYS.items():
        model = model_of(Base.metadata.tables[table_name])
        for column in columns:
            attribute = getattr(model, column)
            keys.update(session.scalars(select(attribute).where(attribute.is_not(None))))
    keys.update(session.scalars(select(Export.file_key).where(Export.file_key.is_not(None))))
    return sorted(keys)


def erase(
    session: Session, user_id: uuid.UUID, blobs: BlobStore, keep_job: uuid.UUID
) -> dict[str, Any]:
    """Remove everything of the user's but the account and the job doing this.
    Returns counts."""
    keys = file_keys(session)
    for key in keys:
        blobs.delete(key)
    removed = restore.clear(session)
    # The queue is not exported, so `clear` leaves it: whatever was waiting goes too.
    session.execute(delete(Job).where(Job.id != keep_job))
    session.flush()
    add_starting_rows(session, user_id)
    return {"files": len(keys), "rows": sum(removed.values())}
