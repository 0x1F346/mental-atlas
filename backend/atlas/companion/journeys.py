"""Journeys, as far as Ljós knows of them (plan v2 sections 8.7 and 9.8).

"While a journey is `in_session`, conversation routes are closed." An altered state
and a chat model do not go together, so while one is in session there is no
conversation at all: the routes answer with a fixed refusal before the safety check,
the context or any model is reached.

The companion's role reads five columns of `journeys` (migration 0043) and none of
what the owner wrote in one.
"""

from sqlalchemy import select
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
