"""Changes to what is already in the atlas, proposed by the pipeline (D-147).

A proposal can say that something in the atlas is no longer right: that a struggle was
worked through, that two concepts are one, that a name is wrong. It is only ever a
proposal. The owner decides on each in the review window, and an approved one is made
as the owner's own edit, by the same code and under the same checks as an edit made on
the map (rules 4 and 20). An undecided one is never made.
"""

import datetime
import uuid
from collections.abc import Mapping
from enum import StrEnum
from typing import Any

from sqlalchemy.orm import Session

from atlas.db.atlas_store import canonical
from atlas.db.models import Edge, LifeArea, Node
from atlas.domain.generated.vocabulary import OWNER_ONLY_FIELDS, NodeType, RecordState
from atlas.domain.labels import TIME_STATUS
from atlas.domain.rules import DIAGNOSIS_KIND, RuleViolation
from atlas.review.edits import Action, Request, Target, get_live, perform
from atlas.review.validate import EditRefused

# Where a goal stands is its own field; everything else that can end has a time status.
PROGRESS = "progress"


class ChangeAction(StrEnum):
    RENAME = "rename"
    DESCRIBE = "describe"
    MOVE = "move"
    RETYPE = "retype"
    MARK = "mark"
    END = "end"
    MERGE = "merge"
    DELETE = "delete"


# Changes to what a concept is embedded from, so its vector has to be made again.
REWORDS = frozenset({ChangeAction.RENAME, ChangeAction.DESCRIBE})
# The order they are made in: a concept is changed before it is folded away or removed.
ORDER = {action: place for place, action in enumerate(ChangeAction)}


def target_kind(action: ChangeAction) -> Target:
    return Target.EDGE if action is ChangeAction.END else Target.NODE


def request_for(session: Session, change: Mapping[str, Any], run_id: uuid.UUID) -> Request | None:
    """The owner's edit that makes this change, or None when it would change nothing.

    Read against the atlas as it is now, so a change already made is not made twice.
    Raises EditRefused when the item is gone or may not be changed this way.
    """
    action = ChangeAction(change["action"])
    kind = target_kind(action)
    row = get_live(session, kind, uuid.UUID(change["target_id"]))
    if row.state == RecordState.MERGED.value:
        raise EditRefused("item_not_found", "This is no longer in the atlas.")
    to = change.get("to") or ""

    def edit(changes: dict[str, Any]) -> Request:
        return Request(Action.EDIT, kind, row.id, changes, proposed_by=run_id)

    if isinstance(row, Edge):
        for end in (row.from_node_id, row.to_node_id):
            _may_change(session.get_one(Node, end))
        ended = row.valid_to is not None and row.valid_to.isoformat() <= to
        return None if ended else edit({"valid_to": to})
    _may_change(row)
    if value_now(session, row, action) == to:
        return None
    match action:
        case ChangeAction.RENAME:
            return edit({"name": to})
        case ChangeAction.DESCRIBE:
            return edit({"description": to})
        case ChangeAction.MOVE:
            return edit({"life_area": to})
        case ChangeAction.RETYPE:
            return edit({"type": to})
        case ChangeAction.MARK:
            return edit({"attributes": {**row.attributes, _standing_field(row): to}})
        case ChangeAction.MERGE:
            # What it is folded into may itself have been folded away since.
            into = get_live(session, Target.NODE, canonical(session, uuid.UUID(to)))
            _may_change(into)
            return Request(Action.MERGE, kind, row.id, into=into.id, proposed_by=run_id)
        case _:
            return Request(Action.DELETE, kind, row.id, proposed_by=run_id)


def value_now(session: Session, node: Node, action: ChangeAction) -> str | None:
    """What a change of this kind would replace. None for one that replaces no value."""
    match action:
        case ChangeAction.RENAME:
            return node.name
        case ChangeAction.DESCRIBE:
            return node.description or ""
        case ChangeAction.MOVE:
            area = session.get(LifeArea, node.life_area_id) if node.life_area_id else None
            return area.key if area else None
        case ChangeAction.RETYPE:
            return node.type
        case ChangeAction.MARK:
            standing = node.attributes.get(_standing_field(node))
            return str(standing) if standing else None
        case _:
            return None


def _may_change(node: Node) -> None:
    """The owner's own concept, and a diagnosis, are changed by the owner alone."""
    if node.is_system or node.attributes.get("is_self") or node.kind == DIAGNOSIS_KIND:
        raise EditRefused("not_proposable", "Only you can change this.")


def _standing_field(node: Node) -> str:
    """The field that says where this concept stands. The edit checks the value itself."""
    typed = NodeType(node.type)
    if typed is NodeType.GOAL:
        return PROGRESS
    if TIME_STATUS in OWNER_ONLY_FIELDS.get(typed, ()):
        return TIME_STATUS
    raise EditRefused("invalid_field", "This cannot be marked that way.")


def is_possible(session: Session, change: Mapping[str, Any], run_id: uuid.UUID) -> bool:
    """Whether the change could be made now and would change something. Changes nothing."""
    try:
        with session.begin_nested() as savepoint:
            request = request_for(session, change, run_id)
            if request is not None:
                perform(session, request, None)
            savepoint.rollback()
    except (EditRefused, RuleViolation):
        return False
    return request is not None


def make_changes(session: Session, changes: list[dict[str, Any]], run_id: uuid.UUID) -> int:
    """Make the changes the owner approved. Returns how many were made.

    Each is made alone: one that no longer fits the atlas is left out and does not hold
    up the rest of the source.
    """
    made = 0
    for change in sorted(changes, key=lambda c: ORDER[ChangeAction(c["action"])]):
        try:
            with session.begin_nested():
                request = request_for(session, change, run_id)
                if request is None:
                    continue
                perform(session, request, None)
                if ChangeAction(change["action"]) in REWORDS:
                    # The embed stage, which comes next, embeds what has no vector.
                    session.get_one(Node, request.id).embedding = None
        except (EditRefused, RuleViolation):
            continue
        made += 1
    return made


def end_date(value: str, said_at: datetime.datetime) -> str:
    """When a relationship ended: the day that was named, or the day it was said."""
    try:
        return datetime.date.fromisoformat(value).isoformat()
    except ValueError:
        return said_at.date().isoformat()
