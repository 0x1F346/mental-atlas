"""Weekly and monthly reviews (plan v2 section 9.12; M28-T3).

"Built on schedule and shown when the owner next opens the space. Not sent anywhere."
The owner reads their reviews here and can ask for one to be built now. Opening the
list is what marks them seen; nothing records how often that happens (rule 17).
"""

import datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.api.deps import AuthDep, DbDep
from atlas.api.routes.insights import InsightOut, insight_out
from atlas.api.routes.map import GraphDep
from atlas.db.models import Insight, UserSettings
from atlas.graph.store import GraphStore, load_graph
from atlas.insights import body, review, runner
from atlas.logging import get_logger
from atlas.schedule import scheduler

router = APIRouter(tags=["reviews"])
log = get_logger("atlas.api.reviews")

ReviewKind = Literal["weekly_review", "monthly_review"]
# How many reviews the list holds, newest first.
LISTED = 60


class ReviewList(BaseModel):
    # Newest first. One whose every paragraph is held back is not listed.
    reviews: list[InsightOut]
    # A review is being built, or waits to be.
    building: bool


class ReviewAsk(BaseModel):
    kind: ReviewKind = "weekly_review"


# How many unseen reviews home looks through for one that still has something to show.
UNSEEN_LOOKED_AT = 4


def newest_unseen(db: Session) -> Insight | None:
    """The newest review made since the owner last opened their reviews that still has
    a line to show. One whose every line rests on something deleted is not offered."""
    seen = db.scalar(select(UserSettings.reviews_seen_at))
    query = (
        select(Insight)
        .where(Insight.kind.in_(review.KINDS))
        .order_by(Insight.created_at.desc(), Insight.id.desc())
        .limit(UNSEEN_LOOKED_AT)
    )
    if seen is not None:
        query = query.where(Insight.created_at > seen)
    rows = list(db.scalars(query))
    if not rows:
        return None
    graph = load_graph(db)
    return next((row for row in rows if body.visible(db, graph, row)[0]), None)


def _listing(db: Session, graph: GraphStore) -> ReviewList:
    rows = db.scalars(
        select(Insight)
        .where(Insight.kind.in_(review.KINDS))
        .order_by(Insight.created_at.desc(), Insight.id.desc())
        .limit(LISTED)
    )
    shown = [insight_out(db, graph, row) for row in rows]
    return ReviewList(
        reviews=[item for item in shown if item.paragraphs],
        building=runner.review_pending(db),
    )


@router.get("/reviews")
def list_reviews(auth: AuthDep, db: DbDep, graph: GraphDep) -> ReviewList:
    """The owner's reviews. Their schedules are made here if they are not yet."""
    scheduler.ensure(db, auth.user_id)
    return _listing(db, graph)


@router.post("/reviews", status_code=202)
def build_review(ask: ReviewAsk, auth: AuthDep, db: DbDep, graph: GraphDep) -> ReviewList:
    """Ask for a review of the period that ends now. No model is called for it."""
    queued = runner.enqueue_review(db, auth.user_id, ask.kind)
    log.info("reviews.asked", kind=ask.kind, queued=queued)
    return _listing(db, graph)


class SeenIn(BaseModel):
    # When the newest review the page showed was written. A review made after that
    # has not been seen, and home still offers it.
    until: datetime.datetime


@router.post("/reviews/seen", status_code=204)
def mark_seen(body: SeenIn, auth: AuthDep, db: DbDep) -> None:
    """The owner has opened their reviews, up to the one the page names: home stops
    offering those. The mark only moves forward, and never past now."""
    now: datetime.datetime | None = db.scalar(select(func.now()))
    until = body.until
    if until.tzinfo is None:
        until = until.replace(tzinfo=datetime.UTC)
    if now is not None:
        until = min(until, now)
    row = db.scalars(select(UserSettings)).first()
    if row is None:
        db.add(UserSettings(user_id=auth.user_id, reviews_seen_at=until))
    elif row.reviews_seen_at is None or row.reviews_seen_at < until:
        row.reviews_seen_at = until
    db.flush()
