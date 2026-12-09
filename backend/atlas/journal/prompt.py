"""The one prompt Ljós offers for a guided journal entry (plan v2 section 9.3).

Built by code, as his return greeting is: from something the last conversation left
open; then a part of the owner's life the atlas knows little about, from the curiosity
queue (M15); or else one of a few fixed lines. Nothing here calls a model. The queue is
read as a conversation reads it: only what he may raise himself, and nothing the owner
has said "not now" to.

A prompt is offered once: a line an entry was already written from is not offered again
while another is free. Each prompt is put through the reproach check before it is used.
The prompt is kept beside the entry for display and is never part of the entry's text.

The lines are a draft by Claude Code and are not reviewed by the owner (D-099).
"""

import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.companion import curiosity, guard
from atlas.db.models import CompanionState, Conversation, JournalEntry

VERSION = "journal_prompt_v1"
THREAD, CURIOSITY, OPEN = "thread", "curiosity", "open"
# One line for each kind of thing the queue can hold, filled with the life area.
AREA_WORDS = {
    "love": "love and closeness",
    "family": "your family",
    "friendships": "your friendships",
    "work": "your work",
    "body_health": "your body and your health",
    "self": "the time you have to yourself",
}
CURIOSITY_LINES = {
    "around": "I know little about {area} so far. Who and what is part of it these days?",
    "inner": "What is {area} like for you at the moment?",
}
# How far down the queue to look for a line that was not written from yet.
QUEUE_DEPTH = 6
THREAD_LINE = "Last time we left something open: {thread}. Where does it stand now?"
OPEN_LINES = (
    "What is taking up the most room in you today?",
    "What happened lately that you are still turning over?",
    "What would you like to remember about today?",
)
# Until the owner has met him, Ljós offers nothing.
NOT_MET = (None, "new")


@dataclass(frozen=True)
class Prompt:
    kind: str
    text: str
    version: str = VERSION


def _threads(session: Session) -> list[str]:
    """What the last ended conversation left open, as his own summary put it."""
    conversation = session.scalars(
        select(Conversation)
        .where(Conversation.ended_at.is_not(None), Conversation.retracted_at.is_(None))
        .order_by(Conversation.ended_at.desc(), Conversation.id.desc())
        .limit(1)
    ).first()
    found = []
    for thread in (conversation.open_threads if conversation else None) or []:
        words = re.sub(r"\s+", " ", str(thread)).strip().rstrip(".?!")
        if words:
            found.append(THREAD_LINE.format(thread=words[0].lower() + words[1:]))
    return found


def build(session: Session) -> Prompt | None:
    """The prompt to offer now, or None when Ljós has nothing to offer."""
    if session.scalar(select(CompanionState.onboarding_stage)) in NOT_MET:
        return None
    used = list(
        session.scalars(
            select(JournalEntry.prompt)
            .where(JournalEntry.prompt.is_not(None))
            .order_by(JournalEntry.created_at.desc(), JournalEntry.id.desc())
        )
    )
    for line in _threads(session):
        if line not in used and not guard.reproaches(line):
            return Prompt(THREAD, line)
    for candidate in curiosity.offered(session, limit=QUEUE_DEPTH):
        topic = curiosity.topic_of(candidate.topic_key)
        if topic is None or topic.area not in AREA_WORDS:
            continue
        line = CURIOSITY_LINES[topic.group].format(area=AREA_WORDS[topic.area])
        if line not in used and not guard.reproaches(line):
            return Prompt(CURIOSITY, line)
    lines = [line for line in OPEN_LINES if not guard.reproaches(line)]
    if not lines:
        return None
    fresh = [line for line in lines if line not in used]
    if fresh:
        return Prompt(OPEN, fresh[0])
    # All were used: the one used longest ago comes round again.
    return Prompt(OPEN, max(lines, key=used.index))
