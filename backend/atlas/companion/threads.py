"""What a conversation left open, as lines Ljós may say unasked.

A thread is a short line the summary model wrote. Before it is put into a greeting or
a journal prompt it gets the checks a reply would get, because nothing else stands
between that model's words and the owner:

- none from a conversation in which a crisis was seen: that conversation was scripted
  to its end, and what it left open is not for a light "want to pick it up?";
- none that reads as a diagnosis or as dosing advice (rule 11);
- none that names something the owner has put off limits;
- none that reproaches (plan v2 section 8.7);
- none that speaks of the owner as "they" (D-162): summaries written before version 2
  of the prompt did, and it is the owner who is being spoken to.

The line is tidied to sit inside a sentence: one space between words, no closing
full stop, a small first letter.
"""

import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.companion import guard, topics
from atlas.companion.safety import SafetyClass
from atlas.db.models import Conversation, ConversationTurn

# "They" may also be somebody else. Such a line is left out too: a greeting without it
# is better than one that talks past the owner.
_ABOUT_THEM = re.compile(r"\b(they|them|their|theirs|themsel(f|ves)|the (person|owner))\b", re.I)


def open_threads(session: Session, conversation: Conversation | None) -> list[str]:
    if conversation is None or conversation.ended_at is None:
        return []
    raw = [
        re.sub(r"\s+", " ", str(thread)).strip().rstrip(".?!")
        for thread in conversation.open_threads or []
    ]
    raw = [words for words in raw if words]
    if not raw:
        return []
    crisis = session.scalar(
        select(func.count())
        .select_from(ConversationTurn)
        .where(
            ConversationTurn.conversation_id == conversation.id,
            ConversationTurn.safety_class == SafetyClass.CRISIS.value,
        )
    )
    if crisis:
        return []
    off = topics.off_limits(session)
    return [
        words[0].lower() + words[1:]
        for words in raw
        if not _ABOUT_THEM.search(words)
        and not guard.language_errors(words)
        and not guard.reproaches(words)
        and not topics.names_closed(session, words, off)
    ]
