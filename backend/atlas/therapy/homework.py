"""Homework: a short list of what the owner means to do between sessions.

An item has a state: `proposed` (something a session suggested, waiting for the
owner), `open`, `done` or `dropped`. Only the owner moves an item from one state to
another, and nothing moves one back to `proposed`. An item that is late is never
marked as such: the list shows a date and draws no conclusion from it (rule 17).
"""

import datetime
import uuid

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from atlas.db.models import HomeworkItem, Statement
from atlas.therapy.errors import TherapyError

PROPOSED, OPEN, DONE, DROPPED = "proposed", "open", "done", "dropped"
STATES = (PROPOSED, OPEN, DONE, DROPPED)
OWNER = "owner"
INTENTION = "intention"
MAX_TEXT_CHARS = 500
# How close a due date must be for the item to be shown on the home page.
DUE_SOON = datetime.timedelta(days=3)


def clean_text(text: str) -> str:
    cleaned = " ".join(text.split())
    if not cleaned:
        raise TherapyError("text_missing", "Say what the homework is.")
    if len(cleaned) > MAX_TEXT_CHARS:
        raise TherapyError("text_too_long", f"Keep it under {MAX_TEXT_CHARS} characters.")
    return cleaned


def get(session: Session, item_id: uuid.UUID) -> HomeworkItem:
    row = session.get(HomeworkItem, item_id)
    if row is None:
        raise TherapyError("homework_not_found", "No such homework.", status=404)
    return row


def create(
    session: Session, user_id: uuid.UUID, *, text: str, due_on: datetime.date | None = None
) -> HomeworkItem:
    """Something the owner wrote themselves. It is theirs at once: `open`."""
    row = HomeworkItem(
        user_id=user_id, text=clean_text(text), due_on=due_on, state=OPEN, origin=OWNER
    )
    session.add(row)
    session.flush()
    return row


def change(
    session: Session,
    row: HomeworkItem,
    *,
    text: str | None = None,
    due_on: datetime.date | None = None,
    clear_due: bool = False,
    state: str | None = None,
) -> HomeworkItem:
    now = session.scalar(select(func.now()))
    assert now is not None
    if text is not None:
        row.text = clean_text(text)
    if clear_due:
        row.due_on = None
    elif due_on is not None:
        row.due_on = due_on
    if state is not None and state != row.state:
        if state not in STATES:
            raise TherapyError("state_unknown", "No such state.")
        if state == PROPOSED:
            # A proposal is made by a session, never by a change.
            raise TherapyError("state_not_allowed", "Homework cannot go back to proposed.")
        row.state = state
        row.done_at = now if state == DONE else None
    row.updated_at = now
    session.flush()
    return row


def remove(session: Session, row: HomeworkItem) -> None:
    session.delete(row)
    session.flush()


def listing(session: Session, state: str | None = None) -> list[HomeworkItem]:
    """The list: what is waiting for the owner first, then what is open by its date
    (an item with no date last), then what is done or dropped, latest first."""
    rank = case(
        (HomeworkItem.state == PROPOSED, 0),
        (HomeworkItem.state == OPEN, 1),
        else_=2,
    )
    query = select(HomeworkItem).order_by(
        rank,
        case((HomeworkItem.state == OPEN, HomeworkItem.due_on), else_=None).asc().nulls_last(),
        HomeworkItem.updated_at.desc(),
        HomeworkItem.id.desc(),
    )
    if state is not None:
        query = query.where(HomeworkItem.state == state)
    return _with_ground(session, list(session.scalars(query)))


def _with_ground(session: Session, rows: list[HomeworkItem]) -> list[HomeworkItem]:
    """Leave out a proposal that rests on a statement the owner has deleted since:
    nothing of a deleted item is shown, and that includes what was proposed from it
    (rule 19). What the owner has taken is theirs and stays."""
    resting = {
        row.from_statement_id
        for row in rows
        if row.state == PROPOSED and row.from_statement_id is not None
    }
    live = (
        set(session.scalars(select(Statement.id).where(Statement.id.in_(resting))))
        if resting
        else set()
    )
    return [
        row
        for row in rows
        if not (
            row.state == PROPOSED and row.origin == INTENTION and row.from_statement_id not in live
        )
    ]


def due_soon(session: Session, today: datetime.date) -> HomeworkItem | None:
    """The open item whose date is nearest, from today to three days on. One whose
    date has passed is not returned: the home page reminds, it does not reproach."""
    return session.scalars(
        select(HomeworkItem)
        .where(
            HomeworkItem.state == OPEN,
            HomeworkItem.due_on >= today,
            HomeworkItem.due_on <= today + DUE_SOON,
        )
        .order_by(HomeworkItem.due_on, HomeworkItem.id)
        .limit(1)
    ).first()
