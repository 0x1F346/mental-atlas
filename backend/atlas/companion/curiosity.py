"""The curiosity queue (plan v2 section 8.5, M15): what Ljós may ask about.

A candidate is a part of the owner's life the atlas knows little about: one life area
and one group of concept types, such as "who and what is there at work". Candidates are
worked out by code from coverage of the live graph; no model is asked. The planner is
the worker's: it runs after every commit and after every change the owner makes.

A candidate is a subject and never a claim about the owner, so it can never be cited.
Ljós words the question himself. Each candidate has a tier, and code decides which
tiers he may raise:

1. light: who and what is there; from the first meeting;
2. feelings: how it feels and what matters; after the first committed conversation;
3. sensitive: only when the owner has switched the tier on. Nothing here proposes a
   tier 3 candidate, and nothing sets that switch yet (D-100).

The wording shown to the model is a draft by Claude Code, not reviewed by the owner.
"""

import datetime
import uuid
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from atlas.companion import topics
from atlas.companion.brief import AREA_NAMES
from atlas.companion.handles import QUESTION, Handles
from atlas.db.models import CompanionState, QuestionCandidate, Source, Statement
from atlas.domain.generated.vocabulary import LifeArea, SourceKind
from atlas.graph.coverage import AREAS, AROUND, INNER, Coverage, measure
from atlas.graph.store import load_graph

VERSION = "curiosity_v1"
LIGHT, FEELINGS, SENSITIVE = 1, 2, 3
OPEN, ASKED = "open", "asked"
NOTHING_KNOWN, LITTLE_KNOWN = "nothing_known", "little_known"
# Known concepts of one group in one area at which he stops being curious about it.
ENOUGH = 3
# How many candidates one reply is shown (plan v2 section 8.3).
OFFERED = 2
# A subject he asked about is not proposed again for this long.
ASK_AGAIN_AFTER = datetime.timedelta(days=7)

GROUP_WORDS = topics.GROUP_WORDS
# The item job that works the queue out again after the owner changes a preference.
PLAN_ACTION = "plan_curiosity"
REASON_WORDS = {
    NOTHING_KNOWN: "The atlas holds nothing here yet.",
    LITTLE_KNOWN: "The atlas holds only a little here.",
}
HEAD = (
    "Curiosity. Parts of the owner's life the atlas knows little about. You may ask "
    "about one of them, in your own words, with one open question, when the talk has "
    "room for it. You never have to. If you do, put its handle in `asked` and set "
    "`question` to `new_topic`. Never write a handle in `text`, and never cite one."
)


@dataclass(frozen=True)
class Topic:
    area: str
    group: str

    @property
    def key(self) -> str:
        return f"{self.area}.{self.group}"

    @property
    def tier(self) -> int:
        # Who and what is there is light talk. How it feels is not, and neither is
        # anything about the body or health.
        if self.group == AROUND and self.area != LifeArea.BODY_HEALTH.value:
            return LIGHT
        return FEELINGS


def topic_of(key: str) -> Topic | None:
    area, _, group = key.partition(".")
    return Topic(area, group) if area in AREAS and group in GROUP_WORDS else None


@dataclass(frozen=True)
class Proposed:
    topic: Topic
    reason: str


def propose(measured: Coverage) -> list[Proposed]:
    """What the atlas knows little about, the thinnest area first. In one area, who and
    what is there comes before how it feels; and how it feels is not asked about an
    area in which nothing at all is known yet."""
    found: list[Proposed] = []
    for area in measured.thinnest():
        for group in (AROUND, INNER):
            known = area.of_group(group).concepts
            if known >= ENOUGH or (group == INNER and area.concepts == 0):
                continue
            found.append(
                Proposed(Topic(area.area, group), LITTLE_KNOWN if known else NOTHING_KNOWN)
            )
    return found


def plan(session: Session, user_id: uuid.UUID, run_id: uuid.UUID | None) -> int:
    """Write the queue again from the atlas as it is now. Worker only. Returns how many
    candidates are open. Running it twice leaves the same rows."""
    now: datetime.datetime | None = session.scalar(select(func.now()))
    assert now is not None
    recently_asked = set(
        session.scalars(
            select(QuestionCandidate.topic_key).where(
                QuestionCandidate.state == ASKED,
                QuestionCandidate.asked_at > now - ASK_AGAIN_AFTER,
            )
        )
    )
    wishes = topics.preferences(session)
    proposed = [
        p
        for p in propose(measure(load_graph(session)))
        if p.topic.key not in recently_asked
        # Nothing under "not now" or "never" is ever in the queue (plan v2 section 8.5).
        and not wishes.off.topic(p.topic.area, p.topic.key)
    ]
    # What the owner said is welcome comes first; the rest keep their order.
    proposed.sort(key=lambda p: not ({p.topic.area, p.topic.key} & wishes.welcome))
    open_now = {
        row.topic_key: row
        for row in session.scalars(select(QuestionCandidate).where(QuestionCandidate.state == OPEN))
    }
    keep = {p.topic.key for p in proposed}
    gone = [row.id for key, row in open_now.items() if key not in keep]
    if gone:
        session.execute(delete(QuestionCandidate).where(QuestionCandidate.id.in_(gone)))
    for rank, item in enumerate(proposed):
        # A candidate that is still wanted keeps its row, so a reply being written
        # while the planner runs can still mark the one it asked.
        row = open_now.get(item.topic.key)
        if row is None:
            row = QuestionCandidate(
                user_id=user_id, life_area=item.topic.area, topic_key=item.topic.key
            )
            session.add(row)
        row.tier, row.reason, row.rank, row.run_id = item.topic.tier, item.reason, rank, run_id
    session.flush()
    return len(proposed)


def allowed_tiers(session: Session) -> frozenset[int]:
    """The tiers Ljós may raise himself now (plan v2 section 8.5). He follows the owner
    into anything; this limits only what he brings up."""
    tiers = {LIGHT}
    talked = session.scalar(
        select(Statement.id)
        .join(Source, Source.id == Statement.source_id)
        .where(Source.kind == SourceKind.CHAT.value)
        .limit(1)
    )
    if talked is not None:
        tiers.add(FEELINGS)
    if session.scalar(select(CompanionState.sensitive_tiers_opened)):
        tiers.add(SENSITIVE)
    return frozenset(tiers)


def offered(session: Session, limit: int = OFFERED) -> list[QuestionCandidate]:
    """The candidates one reply may be shown: open, in a tier he may raise, not off
    limits, the thinnest first. Off limits is read again here and not left to the
    planner, so a "not now" holds from the moment it is given."""
    tiers = allowed_tiers(session)
    off = topics.off_limits(session)
    rows = session.scalars(
        select(QuestionCandidate)
        .where(QuestionCandidate.state == OPEN, QuestionCandidate.tier.in_(tiers))
        .order_by(QuestionCandidate.rank, QuestionCandidate.id)
    )
    return [row for row in rows if not off.topic(row.life_area, row.topic_key)][:limit]


def describe(candidate: QuestionCandidate) -> str:
    topic = topic_of(candidate.topic_key)
    area = AREA_NAMES.get(candidate.life_area, candidate.life_area)
    what = GROUP_WORDS[topic.group] if topic else "this part of their life"
    return f"{area}: {what}. {REASON_WORDS.get(candidate.reason, '')}".strip()


def block(session: Session, handles: Handles) -> str | None:
    """The Curiosity block of one reply, or None when there is nothing to offer."""
    rows = offered(session)
    if not rows:
        return None
    lines = [HEAD]
    for row in rows:
        lines.append(f"- [{handles.handle(QUESTION, row.id)}] {describe(row)}")
    return "\n".join(lines)


def asked_in(session: Session, turn_ids: list[uuid.UUID]) -> dict[uuid.UUID, QuestionCandidate]:
    """The candidate each of these turns asked, for the turns that asked one."""
    if not turn_ids:
        return {}
    found = session.scalars(
        select(QuestionCandidate).where(QuestionCandidate.asked_turn_id.in_(turn_ids))
    )
    return {row.asked_turn_id: row for row in found if row.asked_turn_id is not None}


def mark_asked(session: Session, candidate_id: uuid.UUID, turn_id: uuid.UUID) -> bool:
    """Record that a reply asked this candidate. False when it is no longer open."""
    row = session.scalar(
        select(QuestionCandidate).where(
            QuestionCandidate.id == candidate_id, QuestionCandidate.state == OPEN
        )
    )
    if row is None:
        return False
    row.state, row.asked_at, row.asked_turn_id = ASKED, func.now(), turn_id
    session.flush()
    return True
