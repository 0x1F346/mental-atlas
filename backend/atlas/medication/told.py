"""A dose the owner mentions while talking to Ljós (M21-T3; plan v2 section 9.6).

When the owner writes that they took or skipped something on their list, the page
offers to log it, and the owner's one tap is what writes the row. Nothing is written
here, and no model is involved: the reading is done by code, from the owner's own
words, against the names on their own list (rule 15). Ljós's model is not told about
the list or the offer.

The reading is narrow on purpose. It takes the past tense only ("took", "skipped"),
never a question or a plan, and only for a regimen that is in force. What it misses
costs a visit to the medication page; what it offers wrongly costs one tap on "No".
The phrases are a first draft, not reviewed by the owner.
"""

import datetime
import re
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.models import Regimen, Substance
from atlas.medication import intake, regimens

MAX_OFFERS = 4
_SENTENCE = re.compile(r"[^.?!\n]+[.?!]*")
# Said of a dose that was not taken. Read before the words for one that was.
_SKIPPED = re.compile(
    r"\b(?:skipped|missed|forgot(?:\s+to\s+take)?|(?:did\s*n[o']t|didnt|have\s*n[o']t|"
    r"haven't|did not|have not)\s+(?:take|taken|have|had))\b",
    re.IGNORECASE,
)
_TAKEN = re.compile(
    r"\b(?:took|taken|have\s+had|just\s+had|had)\b",
    re.IGNORECASE,
)
# A sentence about what might be, not about what was.
_NOT_A_REPORT = re.compile(
    r"\b(?:should|shall|could|can|may|might|would|will|going\s+to|gonna|want\s+to|need\s+to|"
    r"have\s+to|if|whether|when\s+i|before\s+i|until|unless|supposed\s+to|about\s+to|"
    r"wish|almost|nearly|never)\b|\bi'll\b",
    re.IGNORECASE,
)
# The owner's whole list, without a name.
_GENERIC = re.compile(
    r"\bmy\s+(?:(?:morning|evening|night|daily)\s+)?"
    r"(?:meds|medication|medications|medicine|medicines|tablets?|pills?|supplements?|vitamins?)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Offer:
    """Something the owner can log with one tap. It holds what is on their own list."""

    regimen_id: uuid.UUID
    substance_name: str
    dose_text: str
    outcome: str


def _outcome(sentence: str) -> str | None:
    """What a sentence reports of a dose: taken, skipped, or nothing."""
    if sentence.rstrip().endswith("?") or _NOT_A_REPORT.search(sentence):
        return None
    if _SKIPPED.search(sentence):
        return intake.SKIPPED
    if _TAKEN.search(sentence):
        return intake.TAKEN
    return None


def _named(name: str, sentence: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(name)}(?!\w)", sentence, re.IGNORECASE) is not None


def offers(session: Session, text: str, today: datetime.date | None = None) -> list[Offer]:
    """What the owner's message reports of the regimens in force, at most four.

    `today` is the day on the server's clock in UTC; a regimen counts as in force a
    day either side of it, so the owner's own time zone cannot hide one."""
    text = text.replace(chr(8217), "'")
    day = today or datetime.datetime.now(datetime.UTC).date()
    margin = datetime.timedelta(days=1)
    rows = list(
        session.execute(
            select(Regimen, Substance)
            .join(Substance, Substance.id == Regimen.substance_id)
            .where(Regimen.started_on <= day + margin)
            .where(Regimen.ended_on.is_(None) | (Regimen.ended_on >= day - margin))
            .order_by(Substance.name, Regimen.started_on.desc(), Regimen.id)
        )
    )
    if not rows:
        return []
    found: dict[uuid.UUID, Offer] = {}
    for sentence in _SENTENCE.findall(text):
        outcome = _outcome(sentence)
        if outcome is None:
            continue
        named = [(r, s) for r, s in rows if _named(s.name, sentence)]
        if not named and _GENERIC.search(sentence):
            # "My meds": everything on the list that has a schedule.
            named = [(r, s) for r, s in rows if r.schedule.get("kind") != regimens.AS_NEEDED]
        for regimen, substance in named:
            found.setdefault(
                regimen.id, Offer(regimen.id, substance.name, regimen.dose_text, outcome)
            )
    return list(found.values())[:MAX_OFFERS]
