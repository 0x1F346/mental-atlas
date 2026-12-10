"""The small built-in set of practices (M24-T2).

Plain, short and ordinary: slow breathing, noticing the body, noticing the room.
Each is written here, not generated, and none makes a claim about what it treats.
A row stands for each in the owner's library so a session can point at it; the
words are kept in step with this file.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from atlas.db.ids import new_id
from atlas.db.models import Practice
from atlas.practices.library import BUILT_IN, READY


@dataclass(frozen=True)
class BuiltIn:
    key: str
    kind: str
    title: str
    minutes: int
    # One step to a paragraph.
    script: str


SET: tuple[BuiltIn, ...] = (
    BuiltIn(
        "slow_breathing",
        "breathwork",
        "Slow breathing",
        5,
        "Sit or lie in a way you can keep for a few minutes. Let your shoulders drop.\n\n"
        "Breathe in through your nose for a count of four, at whatever pace is easy.\n\n"
        "Breathe out through your mouth for a count of six, as if through a straw.\n\n"
        "Keep to that: four in, six out. No holding, no forcing. If the counts feel long, "
        "make them shorter and keep the out-breath a little longer than the in-breath.\n\n"
        "When your mind wanders, which it will, come back to the next count.\n\n"
        "If you feel light-headed, breathe as you normally do. Stop whenever you want.",
    ),
    BuiltIn(
        "body_scan",
        "meditation",
        "Body scan",
        10,
        "Lie down or sit back. Close your eyes if that is comfortable, or rest them on "
        "one spot.\n\n"
        "Bring your attention to your feet. Notice what is there: warmth, pressure, "
        "nothing much. You are only noticing, not changing anything.\n\n"
        "Move slowly upward: lower legs, knees, thighs. Stay a few breaths with each.\n\n"
        "Hips, belly, lower back. Notice the breath moving here.\n\n"
        "Chest, upper back, shoulders. If something is tight, let it be tight and see "
        "whether it shifts on its own.\n\n"
        "Arms, hands, each finger. Then neck, jaw, the muscles around the eyes, the top "
        "of the head.\n\n"
        "Take in the whole body at once for a few breaths. Then move your fingers and "
        "toes and come back to the room. Stop whenever you want.",
    ),
    BuiltIn(
        "five_things",
        "guided",
        "Five things",
        5,
        "This one is for coming back to where you are. Look around the room.\n\n"
        "Name five things you can see. Say them aloud or to yourself, one at a time.\n\n"
        "Name four things you can feel: your feet on the floor, the chair, your "
        "clothes, the air.\n\n"
        "Name three things you can hear, near or far.\n\n"
        "Name two things you can smell, or two smells you like.\n\n"
        "Name one thing you can taste, or take a sip of water and notice it.\n\n"
        "Take one slow breath. You can go round again, or stop here.",
    ),
    BuiltIn(
        "one_minute",
        "other",
        "One minute",
        1,
        "Stop what you are doing. Put both feet on the floor.\n\n"
        "Take three breaths, each a little slower than the last.\n\n"
        "Ask yourself one question and wait for the answer: what do I need in the next "
        "hour?\n\n"
        "That is all. Carry on, or stay a little longer.",
    ),
)
BY_KEY = {one.key: one for one in SET}


def ensure(session: Session, user_id: uuid.UUID) -> None:
    """Make sure the owner's library has a row for each built-in practice, with the
    words as they stand here."""
    held = {
        row.built_in_key: row
        for row in session.scalars(select(Practice).where(Practice.origin == BUILT_IN))
    }
    for one in SET:
        row = held.get(one.key)
        if row is None:
            # The page asks for the list more than once as it opens. Two requests that
            # both find the set missing must not both make it: the second does nothing.
            session.execute(
                insert(Practice)
                .values(
                    id=new_id(),
                    user_id=user_id,
                    kind=one.kind,
                    title=one.title,
                    origin=BUILT_IN,
                    built_in_key=one.key,
                    script=one.script,
                    minutes=one.minutes,
                    status=READY,
                )
                .on_conflict_do_nothing(constraint="uq_practices_built_in")
            )
        elif (row.title, row.script, row.minutes, row.kind) != (
            one.title,
            one.script,
            one.minutes,
            one.kind,
        ):
            row.title, row.script, row.minutes, row.kind = (
                one.title,
                one.script,
                one.minutes,
                one.kind,
            )
            row.updated_at = func.now()
    session.flush()
