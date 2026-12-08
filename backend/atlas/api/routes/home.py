"""Everything the home page needs in one document (plan v2 sections 7 and 9.1).

For now: Ljós's state, how brightly he glows, and the check-in card. His glow shows
what he knows, as the share of the owner's life areas that hold at least one concept.
It never measures how the owner is doing or how often they visit (rule 17). The cards
for what is due and what the atlas surfaced arrive with the tools that feed them.
"""

import datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select

from atlas.api.deps import DbDep
from atlas.api.routes.conversations import GreetingOut, greeting_out
from atlas.db.models import CheckIn, CompanionState, LifeArea, Node
from atlas.domain.generated.vocabulary import NodeType, RecordState
from atlas.signals import check_ins

router = APIRouter(tags=["home"])

LjosState = Literal["listening", "curious", "playful", "quiet"]
# Never fully dark: with nothing known yet he still has a little light of his own.
GLOW_FLOOR = 0.15


class LjosOut(BaseModel):
    state: LjosState
    # 0 to 1: how much of the atlas is lit.
    glow: float
    # False until the owner has met him: home then offers the first meeting.
    met: bool = True


class HomeCard(BaseModel):
    kind: Literal["check_in", "due", "surfaced"]
    title: str
    detail: str | None = None
    # Where the card leads, as a path in the web app.
    href: str


class HomeOut(BaseModel):
    ljos: LjosOut
    # The return greeting; none until the owner has met him.
    greeting: GreetingOut | None = None
    # At most three; the capture button is the fourth and is always there.
    cards: list[HomeCard]


def lit_share(db: DbDep) -> float:
    """The share of life areas with at least one live concept in them."""
    areas = db.scalar(select(func.count()).select_from(LifeArea)) or 0
    lit = (
        db.scalar(
            select(func.count(func.distinct(Node.life_area_id))).where(
                Node.life_area_id.is_not(None),
                Node.state == RecordState.ACTIVE.value,
                Node.type != NodeType.UNSORTED.value,
                Node.is_system.is_(False),
            )
        )
        or 0
    )
    return lit / areas if areas else 0.0


# The card that offers today's check-in. It says nothing of other days (rule 17).
CHECK_IN_CARD = HomeCard(
    kind="check_in",
    title="How are you today?",
    detail="Mood, energy and sleep, in half a minute",
    href="/check-in",
)


def checked_in_since(db: DbDep, day_start: datetime.datetime | None) -> bool:
    """Whether there is a check-in today. The browser says when its day began; without
    that, the day is the server's (UTC)."""
    if day_start is None or day_start.tzinfo is None:
        now = datetime.datetime.now(datetime.UTC)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return db.scalar(select(CheckIn.id).where(CheckIn.at >= day_start).limit(1)) is not None


@router.get("/home")
def get_home(db: DbDep, day_start: datetime.datetime | None = None) -> HomeOut:
    glow = GLOW_FLOOR + (1 - GLOW_FLOOR) * lit_share(db)
    stage = db.scalar(select(CompanionState.onboarding_stage))
    met = stage not in (None, "new")
    # The database's clock, as the check-ins' own times are.
    now = db.scalar(select(func.now()))
    return HomeOut(
        # Quiet after a low check-in, from the number the owner entered (section 8.6).
        ljos=LjosOut(
            state="quiet" if now is not None and check_ins.low_now(db, now) else "listening",
            glow=round(glow, 3),
            met=met,
        ),
        greeting=greeting_out(db) if stage == "met" else None,
        cards=[] if checked_in_since(db, day_start) else [CHECK_IN_CARD],
    )
