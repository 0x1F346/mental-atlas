"""Everything the home page needs in one document (plan v2 sections 7 and 9.1).

For now: Ljós's state, how brightly he glows, the check-in card and what is due for
therapy (an appointment within a week, homework with a date in the next three days)
and for medication (one card while a dose of today has nothing logged).
His glow shows what he knows, as the share of the owner's life areas that hold at
least one concept. It never measures how the owner is doing or how often they visit
(rule 17), and a card never says that something is late. A review made since the owner
last opened their reviews is offered by one card (M28-T3), and so are the questions
about what they added (D-148); neither is sent anywhere.
"""

import datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select

from atlas.api.deps import AuthDep, DbDep
from atlas.api.routes.conversations import GreetingOut, greeting_out
from atlas.api.routes.reviews import newest_unseen
from atlas.companion import journeys
from atlas.db.models import CheckIn, CompanionState, LifeArea, Node
from atlas.domain.generated.vocabulary import NodeType, RecordState
from atlas.insights import review
from atlas.medication import intake
from atlas.questions.store import open_questions
from atlas.schedule import scheduler
from atlas.signals import check_ins
from atlas.therapy import appointments, homework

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
    kind: Literal["check_in", "due", "surfaced", "question"]
    title: str
    detail: str | None = None
    # When the thing is, for the browser to word in the owner's own time zone.
    at: datetime.datetime | None = None
    # Where the card leads, as a path in the web app.
    href: str


class HomeOut(BaseModel):
    ljos: LjosOut
    # The return greeting; none until the owner has met him.
    greeting: GreetingOut | None = None
    # Everything that is for today, in the order it is offered.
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


def due_cards(db: DbDep, now: datetime.datetime, today: datetime.date | None) -> list[HomeCard]:
    """What is due for therapy: the next appointment if it is within a week, and the
    homework whose date is nearest. Homework whose date has passed is not shown."""
    cards = []
    appointment = appointments.coming_up(db, now)
    if appointment is not None:
        cards.append(HomeCard(kind="due", title="Therapy", at=appointment.at, href="/therapy"))
    item = homework.due_soon(db, today or now.date())
    if item is not None:
        cards.append(HomeCard(kind="due", title="For therapy", detail=item.text, href="/therapy"))
    return cards


def medication_cards(
    db: DbDep, day_start: datetime.datetime | None, today: datetime.date | None
) -> list[HomeCard]:
    """One card while a dose scheduled for today has nothing logged. It names nothing
    and counts nothing; an earlier day is never brought up."""
    if day_start is None or day_start.tzinfo is None:
        return []
    if not intake.anything_open(db, day_start, today):
        return []
    return [HomeCard(kind="due", title="Medication", detail="For today", href="/medication")]


def review_cards(db: DbDep) -> list[HomeCard]:
    """One card for the newest review the owner has not opened yet."""
    row = newest_unseen(db)
    if row is None:
        return []
    title = "Your month in review" if row.kind == review.MONTHLY else "Your week in review"
    return [HomeCard(kind="surfaced", title=title, href=f"/reviews/{row.id}")]


def question_cards(db: DbDep) -> list[HomeCard]:
    """One card while there are questions about what the owner added (D-148)."""
    waiting = len(open_questions(db))
    if not waiting:
        return []
    title = "A question for you" if waiting == 1 else f"{waiting} questions for you"
    detail = "About what you added. Answer the ones you want to"
    return [HomeCard(kind="question", title=title, detail=detail, href="/questions")]


@router.get("/home")
def get_home(
    auth: AuthDep,
    db: DbDep,
    day_start: datetime.datetime | None = None,
    today: datetime.date | None = None,
) -> HomeOut:
    # Opening the space is what starts the owner's schedules.
    scheduler.ensure(db, auth.user_id)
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
        # While a journey is in session Ljós is away: no greeting, here as on his own page.
        greeting=greeting_out(db) if stage == "met" and not journeys.in_session(db) else None,
        cards=[
            *([] if checked_in_since(db, day_start) else [CHECK_IN_CARD]),
            *review_cards(db),
            *(due_cards(db, now, today) if now is not None else []),
            *medication_cards(db, day_start, today),
            *question_cards(db),
        ],
    )
