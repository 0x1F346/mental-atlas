"""What the owner says about being asked (plan v2 sections 7 and 9.13, M15-T3).

`GET /topics` lists every life area with the owner's preference for it, and any other
preference that holds. `PUT /topics` sets, changes or lifts one. These routes are the
owner's, not the companion's: they use the application's session. The queue is the
worker's, so a change here only asks the worker to work it out again; what Ljós is
offered is filtered when it is read, so a "not now" holds from the moment it is stored.
"""

import datetime
import uuid
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.companion import curiosity, topics
from atlas.companion.brief import AREA_NAMES
from atlas.domain.generated.vocabulary import LifeArea
from atlas.graph.coverage import AREAS
from atlas.logging import get_logger
from atlas.pipeline import queue

router = APIRouter(tags=["topics"])
log = get_logger("atlas.api.topics")

Preference = Literal["not_now", "never", "welcome"]
Scope = Literal["life_area", "node", "topic_key"]
Origin = Literal["settings", "conversation"]


class AreaTopic(BaseModel):
    key: LifeArea
    name: str
    # None: the owner has said nothing about it.
    preference: Preference | None = None
    until: datetime.datetime | None = None
    origin: Origin | None = None


class OtherTopic(BaseModel):
    """A preference for one concept or one topic of the queue."""

    scope: Scope
    target: str
    # The concept's name, or the topic in words.
    label: str
    preference: Preference
    until: datetime.datetime | None = None
    origin: Origin


class TopicsOut(BaseModel):
    areas: list[AreaTopic]
    others: list[OtherTopic]


class TopicIn(BaseModel):
    scope: Scope
    # A life area's key, a concept's id, or a topic's key such as "work.around".
    target: str = Field(max_length=80)
    # None lifts whatever was said about it.
    preference: Preference | None
    # When a "not now" ends by itself. Left out: it holds until the owner lifts it.
    until: datetime.datetime | None = None
    origin: Origin = "settings"


def topics_out(db: Session) -> TopicsOut:
    held = topics.rows(db)
    by_area = {row.target: row for row in held if row.scope == topics.LIFE_AREA}
    names = topics.node_names(
        db, frozenset(uuid.UUID(row.target) for row in held if row.scope == topics.NODE)
    )
    others: list[OtherTopic] = []
    for row in held:
        if row.scope == topics.LIFE_AREA:
            continue
        if row.scope == topics.NODE:
            # A preference for a concept the owner has deleted is not shown (rule 19).
            label = names.get(uuid.UUID(row.target))
            if label is None:
                continue
        else:
            label = topics.describe_topic(row.target)
        # The stored values are held to these sets by check constraints.
        fields: dict[str, Any] = {
            "scope": row.scope,
            "preference": row.preference,
            "origin": row.origin,
        }
        others.append(OtherTopic(target=row.target, label=label, until=row.until, **fields))
    areas: list[AreaTopic] = []
    for area in AREAS:
        said = by_area.get(area)
        fields = {"preference": said.preference, "origin": said.origin} if said else {}
        areas.append(
            AreaTopic(
                key=LifeArea(area),
                name=AREA_NAMES[area],
                until=said.until if said else None,
                **fields,
            )
        )
    return TopicsOut(areas=areas, others=others)


@router.get("/topics")
def get_topics(db: DbDep) -> TopicsOut:
    return topics_out(db)


@router.put("/topics")
def put_topic(body: TopicIn, db: DbDep, auth: AuthDep) -> TopicsOut:
    if body.until is not None and body.until.tzinfo is None:
        raise ApiError(422, "until_needs_a_time_zone", "Give the date with a time zone.")
    try:
        topics.set_preference(
            db,
            auth.user_id,
            body.scope,
            body.target,
            body.preference,
            until=body.until,
            origin=body.origin,
        )
    except topics.TopicError as error:
        raise ApiError(422, error.code, "There is no such subject.") from None
    # The worker works the queue out again; nothing here writes it.
    queue.enqueue_item(db, auth.user_id, {"action": curiosity.PLAN_ACTION})
    log.info("topics.updated", scope=body.scope, preference=body.preference or "lifted")
    return topics_out(db)
