"""One time a practice was done (M24-T1 and T4).

Started and ended by the owner. A check-in before or after is an ordinary check-in
the owner made; the session only points at it. A note becomes a source of kind `note`
and takes the path a journal entry takes; the session keeps a pointer to it.
"""

import datetime
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.models import CheckIn, Practice, PracticeSession
from atlas.domain.generated.vocabulary import SourceKind
from atlas.pipeline import sources
from atlas.practices import library
from atlas.practices.errors import PracticeError
from atlas.providers.base import BlobStore

NOTE_TITLE = "Practice note"
MAX_NOTE_CHARS = 4000
# A session may be noted a little into the future of the server's clock, no more.
CLOCK_SLACK = datetime.timedelta(minutes=5)


def _now(session: Session) -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


def _check_in(session: Session, check_in_id: uuid.UUID) -> uuid.UUID:
    if session.get(CheckIn, check_in_id) is None:
        raise PracticeError("check_in_not_found", "No such check-in.", status=404)
    return check_in_id


def get(session: Session, session_id: uuid.UUID) -> PracticeSession:
    row = session.get(PracticeSession, session_id)
    if row is None:
        raise PracticeError("session_not_found", "No such session.", status=404)
    return row


def start(
    session: Session,
    user_id: uuid.UUID,
    practice: Practice,
    *,
    before_check_in_id: uuid.UUID | None = None,
) -> PracticeSession:
    if practice.status != library.READY:
        raise PracticeError(
            "practice_not_reviewed", "Read this practice and keep it before using it.", 409
        )
    row = PracticeSession(user_id=user_id, practice_id=practice.id, started_at=_now(session))
    if before_check_in_id is not None:
        row.before_check_in_id = _check_in(session, before_check_in_id)
    session.add(row)
    session.flush()
    return row


def change(
    session: Session,
    row: PracticeSession,
    blobs: BlobStore,
    *,
    end: bool = False,
    before_check_in_id: uuid.UUID | None = None,
    after_check_in_id: uuid.UUID | None = None,
    note: str | None = None,
) -> PracticeSession:
    """End a session, point it at a check-in, or add its note. A session has one note;
    it is written once."""
    if end and row.ended_at is None:
        row.ended_at = max(_now(session), row.started_at)
    if before_check_in_id is not None:
        row.before_check_in_id = _check_in(session, before_check_in_id)
    if after_check_in_id is not None:
        row.after_check_in_id = _check_in(session, after_check_in_id)
    text = (note or "").strip()
    if text:
        if row.note_source_id is not None:
            raise PracticeError("note_exists", "This session already has its note.", 409)
        if len(text) > MAX_NOTE_CHARS:
            raise PracticeError("note_too_long", "That note is too long.")
        source = sources.create_text_source(
            session,
            row.user_id,
            blobs,
            kind=SourceKind.NOTE,
            title=NOTE_TITLE,
            occurred_at=row.ended_at or row.started_at,
            text=text,
            # Two sessions may end with the same few words.
            unique=False,
        )
        row.note_source_id = source.id
    session.flush()
    return row


def remove(session: Session, row: PracticeSession) -> None:
    """Remove the record of a session. Its note, a source of its own, stays."""
    session.delete(row)
    session.flush()


def listing(
    session: Session,
    *,
    practice_id: uuid.UUID | None = None,
    since: datetime.datetime | None = None,
    until: datetime.datetime | None = None,
    limit: int = 100,
) -> list[PracticeSession]:
    """Sessions, newest first."""
    query = select(PracticeSession).order_by(
        PracticeSession.started_at.desc(), PracticeSession.id.desc()
    )
    if practice_id is not None:
        query = query.where(PracticeSession.practice_id == practice_id)
    if since is not None:
        query = query.where(PracticeSession.started_at >= since)
    if until is not None:
        query = query.where(PracticeSession.started_at < until)
    return list(session.scalars(query.limit(limit)))
