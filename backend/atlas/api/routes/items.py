"""The owner's changes to committed items: edit, delete, restore, merge and split.

Each request is checked here, at once, by running the change inside a savepoint that
is always rolled back, so a refusal reaches the owner with its reason. The change
itself is queued as an item job: the worker stays the only writer to the atlas
(plan v2 section 6A). Every change is logged with before and after values.
"""

import datetime
import uuid
from enum import StrEnum
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.db.models import ItemEdit, Job
from atlas.domain.rules import RuleViolation
from atlas.logging import get_logger
from atlas.pipeline import queue
from atlas.review import edits
from atlas.review.edits import REAPPLIED, Action, Request, Target
from atlas.review.items import Reason
from atlas.review.validate import EditRefused

router = APIRouter(tags=["items"])
log = get_logger("atlas.api.items")


class ItemPath(StrEnum):
    """The kinds of item the owner can change, as they appear in a path."""

    NODES = "nodes"
    EDGES = "edges"
    STATEMENTS = "statements"
    EVIDENCE = "evidence"


TARGETS = {
    ItemPath.NODES: Target.NODE,
    ItemPath.EDGES: Target.EDGE,
    ItemPath.STATEMENTS: Target.STATEMENT,
    ItemPath.EVIDENCE: Target.EVIDENCE,
}


class ItemEditIn(BaseModel):
    changes: dict[str, Any]
    reason: Reason | None = None
    # Confirms an edit that removes relationships, such as a change of type.
    confirm: bool = False


class MergeIn(BaseModel):
    into: uuid.UUID
    reason: Reason | None = None


class SplitIn(BaseModel):
    statement_ids: list[uuid.UUID]
    # The new concept's name, and any other field to set on it.
    changes: dict[str, Any] = {}
    reason: Reason | None = None


class JobOut(BaseModel):
    id: uuid.UUID
    status: Literal["queued", "running", "succeeded", "failed"]
    error: str | None


class ItemEditOut(BaseModel):
    id: uuid.UUID
    action: Action
    reason: Reason | None
    edited_at: datetime.datetime
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    # Logged when a reprocess recreated the item and the owner's change was applied again.
    reapplied: bool


def _queue(db: Session, auth_user: uuid.UUID, request: Request) -> JobOut:
    """Check the change by running it and rolling it back, then queue it for the worker."""
    try:
        with db.begin_nested() as savepoint:
            edits.perform(db, request, None)
            savepoint.rollback()
    except EditRefused as refused:
        status = 404 if refused.code == "item_not_found" else 422
        raise ApiError(status, refused.code, refused.reason, keys=refused.keys or None) from None
    except RuleViolation as violation:
        raise ApiError(422, violation.code, "That would break a rule of the atlas.") from None
    db.expire_all()
    job = queue.enqueue_item(db, auth_user, request.payload())
    log.info("item.queued", job_id=job.id, action=request.action, kind=request.kind)
    return JobOut(id=job.id, status="queued", error=None)


@router.patch("/{kind}/{item_id}", status_code=202)
def edit_item(
    kind: ItemPath, item_id: uuid.UUID, body: ItemEditIn, db: DbDep, auth: AuthDep
) -> JobOut:
    """Change an item's fields. A node's old name stays as another name."""
    request = Request(Action.EDIT, TARGETS[kind], item_id, body.changes, body.reason, body.confirm)
    return _queue(db, auth.user_id, request)


@router.delete("/{kind}/{item_id}", status_code=202)
def delete_item(
    kind: ItemPath,
    item_id: uuid.UUID,
    db: DbDep,
    auth: AuthDep,
    reason: Reason | None = None,
) -> JobOut:
    """Soft-delete an item and what depends on it. It can be restored."""
    return _queue(db, auth.user_id, Request(Action.DELETE, TARGETS[kind], item_id, reason=reason))


@router.post("/{kind}/{item_id}/restore", status_code=202)
def restore_item(kind: ItemPath, item_id: uuid.UUID, db: DbDep, auth: AuthDep) -> JobOut:
    """Bring back a deleted item and exactly what its delete took with it."""
    return _queue(db, auth.user_id, Request(Action.RESTORE, TARGETS[kind], item_id))


@router.post("/nodes/{node_id}/merge", status_code=202)
def merge_node(node_id: uuid.UUID, body: MergeIn, db: DbDep, auth: AuthDep) -> JobOut:
    """Fold this concept into another of the same type."""
    request = Request(Action.MERGE, Target.NODE, node_id, reason=body.reason, into=body.into)
    return _queue(db, auth.user_id, request)


@router.post("/nodes/{node_id}/split", status_code=202)
def split_node(node_id: uuid.UUID, body: SplitIn, db: DbDep, auth: AuthDep) -> JobOut:
    """Move the quotes from some statements to a new concept."""
    request = Request(
        Action.SPLIT,
        Target.NODE,
        node_id,
        body.changes,
        body.reason,
        statement_ids=body.statement_ids,
    )
    return _queue(db, auth.user_id, request)


@router.get("/jobs/{job_id}")
def get_job(job_id: uuid.UUID, db: DbDep) -> JobOut:
    job = db.get(Job, job_id)
    if job is None:
        raise ApiError(404, "job_not_found", "No such job.")
    status: Any = job.status
    return JobOut(id=job.id, status=status, error=job.error)


@router.get("/{kind}/{item_id}/history")
def item_history(kind: ItemPath, item_id: uuid.UUID, db: DbDep) -> list[ItemEditOut]:
    """Every change to this item, newest first, with its before and after values."""
    rows = db.scalars(
        select(ItemEdit)
        .where(ItemEdit.target_kind == TARGETS[kind].value, ItemEdit.target_id == item_id)
        .order_by(ItemEdit.edited_at.desc(), ItemEdit.id.desc())
    )
    return [
        ItemEditOut(
            id=row.id,
            action=Action(row.action),
            reason=Reason(row.reason) if row.reason else None,
            edited_at=row.edited_at,
            before=row.before,
            after={k: v for k, v in (row.after or {}).items() if k != REAPPLIED} or None,
            reapplied=REAPPLIED in (row.after or {}),
        )
        for row in rows
    ]
