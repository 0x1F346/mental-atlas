"""Pointing outward (plan v2 section 8.7): "When the owner has a therapy appointment
within a week, relevant replies may suggest bringing the topic there."

Two halves, both in code:

- the fact reaches Ljós only while it is true: one block, given when an appointment
  lies within the coming week, and absent otherwise;
- a reply that speaks of a session to come when no such block was given is refused,
  like any other claim about the owner that nothing backs.

An appointment is the owner's own record. Nothing is read from it but its time, and
nothing here says or asks whether a session was attended (rule 17): past appointments
are never given to him.
"""

import datetime
import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.models import TherapyAppointment

VERSION = "outward_v1"
SOON = datetime.timedelta(days=7)
# Draft wording, not reviewed by the owner (M20-T7).
LINE = (
    "Coming up. The owner sees their therapist {when}. If what they bring up in this "
    "conversation is something a session could help with, you may say, once, that it "
    "could be worth bringing there. Speak of the session as coming up or as their next "
    "one, not as a day or a time: the time above is in UTC and may fall on another day "
    "for them. Do not bring the appointment up otherwise, do not ask whether they will "
    "go, and say nothing about earlier sessions being kept or missed."
)
# A session to come, in a reply's own words. An hour the owner might give to writing is
# called a session too, and is nobody's appointment.
_OWN_TIME = "".join(
    rf"(?<!\b{kind}\s)" for kind in ("journaling", "journalling", "journal", "writing", "breathing")
)
_SESSION = rf"(?:therapy\s+)?{_OWN_TIME}(?:session|appointment)"
_AHEAD = (
    r"today|tonight|tomorrow|this\s+(?:week|morning|afternoon|evening)|next\s+week|"
    r"(?:on|this|next)\s+(?:mon|tues|wednes|thurs|fri|satur|sun)day|coming\s+up|in\s+\w+\s+days?"
)
_UPCOMING = re.compile(
    rf"\b(?:your|the)\s+(?:next\s+|upcoming\s+){_SESSION}\b"
    rf"|\b{_SESSION}\s+(?:is\s+)?(?:{_AHEAD})\b"
    rf"|\b(?:see|seeing|meet|meeting)\s+(?:your\s+therapist|her|him|them)\s+(?:{_AHEAD})\b"
    rf"|\bwhen\s+you\s+(?:next\s+)?see\s+your\s+therapist\b"
    rf"|\bbring\s+(?:it|this|that)\s+(?:up\s+)?(?:to|at|in)\s+(?:your|the)\s+(?:next\s+)?{_SESSION}\b",
    re.IGNORECASE,
)

_THERAPY = re.compile(
    r"\b(?:therap\w+|sessions?|appointments?|counsell?ors?|counsell?ing|psycholog\w+)\b",
    re.IGNORECASE,
)


def coming(session: Session) -> TherapyAppointment | None:
    """The next appointment, if it lies within the coming week."""
    now: datetime.datetime | None = session.scalar(select(func.now()))
    assert now is not None
    return session.scalars(
        select(TherapyAppointment)
        .where(TherapyAppointment.at >= now, TherapyAppointment.at < now + SOON)
        .order_by(TherapyAppointment.at, TherapyAppointment.id)
        .limit(1)
    ).first()


def when(at: datetime.datetime, now: datetime.datetime) -> str:
    """How far off an appointment is, and its time in UTC as the check-ins are given."""
    days = (at.astimezone(datetime.UTC).date() - now.astimezone(datetime.UTC).date()).days
    near = "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"
    return f"{near} ({at.astimezone(datetime.UTC):%Y-%m-%d %H:%M} UTC)"


def block(session: Session) -> str | None:
    """The line that tells him of the appointment, or None when none is within a week."""
    appointment = coming(session)
    if appointment is None:
        return None
    now: datetime.datetime | None = session.scalar(select(func.now()))
    assert now is not None
    return LINE.format(when=when(appointment.at, now))


def names_a_session_to_come(text: str) -> bool:
    """Whether a reply speaks of a therapy session that is still ahead."""
    return bool(_UPCOMING.search(text.replace(chr(8217), "'")))


def speaks_of_therapy(text: str) -> bool:
    """Whether the owner's own message speaks of therapy. He may answer what they have
    just told him about a session, whatever the calendar holds."""
    return bool(_THERAPY.search(text))
