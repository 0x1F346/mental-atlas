"""Journeys, as far as Ljós knows of them (plan v2 sections 8.7 and 9.8).

"While a journey is `in_session`, conversation routes are closed." An altered state
and a chat model do not go together, so while one is in session there is no
conversation at all: the routes answer with a fixed refusal before the safety check,
the context or any model is reached.

Afterwards (section 9.8): "Ljós asks open questions in the days after." Journey
records are not sent to a provider unless the owner raises them (plan v2 section 14),
so he is told only when the owner has asked for it on the journey itself, and then
only that a planned session ended and how long ago. He may ask one open question about
the days since. He gives no view on what happened, on any substance, or on doing it
again; the guard refuses a reply that does.

The companion's role reads five columns of `journeys` (migration 0043) and none of
what the owner wrote in one.
"""

import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.models import Journey

IN_SESSION = "in_session"
CLOSED_CODE = "journey_in_session"
# Shown in place of the conversation. Draft wording, not reviewed by the owner.
CLOSED_TEXT = (
    "Ljós is away while your journey is in session. Your grounding notes, your sitter "
    "and your bad-day plan are on the session screen."
)


def in_session(session: Session) -> bool:
    """Whether a journey of the owner's is in session now."""
    return (
        session.scalar(select(Journey.id).where(Journey.stage == IN_SESSION).limit(1)) is not None
    )


VERSION = "integration_v1"
INTEGRATING = "integrating"
# How long after a session he is told of it.
FOLLOW_UP = datetime.timedelta(days=14)
# Draft wording, not reviewed by the owner (M25-T4).
LINE = (
    "The days after. The owner had a planned intensive session that ended {when}, and "
    "has asked that you check in about the days since. When the conversation has room "
    "for it you may ask one open question about how the days since have been. Follow "
    "what they say and leave it if they would rather not. Ask nothing about what was "
    "taken or how much. Do not say what the experience meant. Give no view on doing "
    "it again, and no advice on any substance: those are for their therapist and "
    "their prescriber. Do not bring it up a second time in this conversation."
)


def ended(session: Session) -> datetime.datetime | None:
    """When the journey the owner asked him to follow up on ended, if it is recent."""
    now: datetime.datetime | None = session.scalar(select(func.now()))
    assert now is not None
    return session.scalar(
        select(Journey.ended_at)
        .where(
            Journey.stage == INTEGRATING,
            Journey.follow_up.is_(True),
            Journey.ended_at >= now - FOLLOW_UP,
        )
        .order_by(Journey.ended_at.desc())
        .limit(1)
    )


def when(at: datetime.datetime, now: datetime.datetime) -> str:
    days = (now.astimezone(datetime.UTC).date() - at.astimezone(datetime.UTC).date()).days
    return "today" if days <= 0 else "yesterday" if days == 1 else f"{days} days ago"


def block(session: Session) -> str | None:
    """The line that tells him of the days after, or None."""
    at = ended(session)
    if at is None:
        return None
    now: datetime.datetime | None = session.scalar(select(func.now()))
    assert now is not None
    return LINE.format(when=when(at, now))
