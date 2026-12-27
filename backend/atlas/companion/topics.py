"""Topic preferences (plan v2 sections 6 and 8.7, M15-T3): what the owner has said about
being asked.

"Not now" and "never" put a subject off limits: a life area, one concept, or one topic
of the curiosity queue. Code then keeps it out of the queue and out of what Ljós is
offered, tells him so in a block of its own, and refuses a question of his that takes
it up. He still follows the owner into anything the owner raises: these limit only
what he brings up himself. "Welcome" moves a subject to the front of the queue.

A "not now" holds until the owner lifts it in settings, or until its date if it has
one (D-100). Inside a conversation it can be given by a button, or in the owner's own
words in answer to a question from the queue; a short phrase list reads those words.
That list and the block's wording are a draft by Claude Code, not reviewed by the owner.
"""

import datetime
import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from atlas.companion import handles
from atlas.companion.brief import AREA_NAMES
from atlas.companion.handles import Item
from atlas.db.models import Edge, Evidence, LifeArea, Node, NodeAlias, TopicPreference
from atlas.domain.generated.vocabulary import LifeArea as AreaKey
from atlas.domain.generated.vocabulary import RecordState
from atlas.domain.people import is_pronoun
from atlas.graph.coverage import AREAS, AROUND, GROUP_OF, GROUPS, INNER

SELF_AREA = AreaKey.SELF.value

VERSION = "off_limits_v1"
NOT_NOW, NEVER, WELCOME = "not_now", "never", "welcome"
PREFERENCES = (NOT_NOW, NEVER, WELCOME)
LIFE_AREA, NODE, TOPIC_KEY = "life_area", "node", "topic_key"
SCOPES = (LIFE_AREA, NODE, TOPIC_KEY)
SETTINGS, CONVERSATION = "settings", "conversation"
GROUP_WORDS = {
    AROUND: "who and what is there",
    INNER: "how it feels and what matters there",
}
HEAD = (
    "Off limits. The owner has said not now to these. Do not ask about them and do not "
    "bring them up yourself. If the owner brings one up, you may follow them."
)
DECLINED_LINE = (
    "The owner has just said not now to what you asked about ({subject}). Let it go: "
    "do not ask about it again and do not explain yourself."
)
# The owner's own words for "not now", read only in answer to a question from the queue.
# Read narrowly: a line taken for "not now" closes a subject without a word, so an
# ordinary answer must never match ("I want to leave this job", "I don't want to go
# to work", "he cancelled another time"). A decline this misses costs little: the
# button under the question is there, and nothing is asked twice in a row.
_END = r"(?=\s*(?:,\s*(?:please|thanks|thank you|lj[oó]s))?\s*(?:[.!?]|$))"
_ABOUT = (
    r"(?:(?:talk|speak)(?:ing)?(?:\s+about\b|" + _END + r")|"
    r"discuss(?:ing)?\s+(?:it|that|this)\b|"
    r"go(?:ing)?\s+(?:into\s+(?:it|that|this)\b|there\b)|"
    r"get(?:ting)?\s+into\s+(?:it|that|this)\b|"
    r"answer(?:ing)?(?:\s+(?:it|that|this))?" + _END + r")"
)
_REFUSE = (
    r"(?:rather not|prefer not to|(?:don't|do not|dont) (?:(?:want|wish|care) to|feel like)|"
    r"not (?:going|ready) to|let's not|lets not|let us not|can we not)"
)
# What may follow "leave that", "skip it", "pass": the end of the clause or a word
# that keeps it about the question, never a thing ("leave this job", "drop this course").
_TAIL = (
    r"(?=\s*(?:[,.!?;]|$)|\s+(?:please|alone|there|be|"
    r"for (?:now|today|later|another time))\b)"
)
_LEAD = (
    r"(?:^|[.!?;,]\s*)(?:please\s+|just\s+|let's\s+|lets\s+|"
    r"(?:can|could) (?:we|you)\s+(?:please\s+)?)?"
)
_DECLINES = re.compile(
    r"\bnot (?:right )?now\b|\bnot (?:today|tonight)\b|none of your business|"
    r"\b(?:maybe|perhaps|ask(?: me)?(?: about (?:it|that|this))?|"
    r"(?:talk|speak) about (?:it|that|this))\s+(?:another time|some other time|later)\b|"
    r"(?:^|[.!?;,]\s*)(?:another time|some other time)" + _END + r"|"
    r"\b"
    + _REFUSE
    + r"(?:\s+"
    + _ABOUT
    + r"|"
    + _END
    + r")|"
    + _LEAD
    + r"(?:(?:don't|do not|dont) ask(?: me)?(?:\s+about\b|\s+that\b|"
    + _END
    + r")|"
    r"(?:leave|skip|drop) (?:it|that|this)(?: one)?" + _TAIL + r"|"
    r"pass(?: on (?:it|that|this))?" + _TAIL + r")|"
    r"\bi(?:'ll| will) pass" + _TAIL,
    re.IGNORECASE,
)


class TopicError(Exception):
    """A preference that cannot be stored. Carries a code, no content."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def declines(text: str) -> bool:
    """Whether the owner's words say "not now"."""
    return bool(_DECLINES.search(text.replace(chr(8217), "'").strip()))


def topic_parts(key: str) -> tuple[str, str] | None:
    """The life area and the group of a topic key such as "work.around"."""
    area, _, group = key.partition(".")
    return (area, group) if area in AREAS and group in GROUPS else None


def area_name(area: str) -> str:
    return AREA_NAMES.get(area, area)


def describe_topic(key: str) -> str:
    parts = topic_parts(key)
    if parts is None:
        return key
    return f"{AREA_NAMES.get(parts[0], parts[0])}: {GROUP_WORDS[parts[1]]}"


@dataclass(frozen=True)
class OffLimits:
    """What Ljós may not raise himself now."""

    areas: frozenset[str] = frozenset()
    topic_keys: frozenset[str] = frozenset()
    nodes: frozenset[uuid.UUID] = frozenset()

    def __bool__(self) -> bool:
        return bool(self.areas or self.topic_keys or self.nodes)

    def topic(self, life_area: str, topic_key: str) -> bool:
        return life_area in self.areas or topic_key in self.topic_keys


@dataclass(frozen=True)
class Preferences:
    off: OffLimits = field(default_factory=OffLimits)
    # Welcome life areas and topic keys.
    welcome: frozenset[str] = frozenset()


def _now(session: Session) -> datetime.datetime:
    now: datetime.datetime | None = session.scalar(select(func.now()))
    assert now is not None
    return now


def rows(session: Session) -> list[TopicPreference]:
    """Every preference that holds now: one whose date has passed is left out."""
    return list(
        session.scalars(
            select(TopicPreference)
            .where(or_(TopicPreference.until.is_(None), TopicPreference.until > func.now()))
            .order_by(TopicPreference.scope, TopicPreference.target)
        )
    )


def preferences(session: Session) -> Preferences:
    areas: set[str] = set()
    keys: set[str] = set()
    nodes: set[uuid.UUID] = set()
    welcome: set[str] = set()
    for row in rows(session):
        if row.preference == WELCOME:
            welcome.add(row.target)
        elif row.scope == LIFE_AREA:
            areas.add(row.target)
        elif row.scope == TOPIC_KEY:
            keys.add(row.target)
        elif row.scope == NODE:
            nodes.add(uuid.UUID(row.target))
    return Preferences(
        OffLimits(frozenset(areas), frozenset(keys), frozenset(nodes)), frozenset(welcome)
    )


def off_limits(session: Session) -> OffLimits:
    return preferences(session).off


def _check_target(session: Session, scope: str, target: str) -> str:
    if scope == LIFE_AREA and target in AREAS:
        return target
    if scope == TOPIC_KEY and topic_parts(target) is not None:
        return target
    if scope == NODE:
        try:
            node_id = uuid.UUID(target)
        except ValueError:
            raise TopicError("unknown_topic") from None
        # Read through the live filter: a deleted concept cannot be named.
        found = session.scalar(
            select(Node.id).where(Node.id == node_id, Node.state == RecordState.ACTIVE.value)
        )
        if found is not None:
            return str(node_id)
    raise TopicError("unknown_topic")


def set_preference(
    session: Session,
    user_id: uuid.UUID,
    scope: str,
    target: str,
    preference: str | None,
    *,
    until: datetime.datetime | None = None,
    origin: str = SETTINGS,
) -> None:
    """Store, change or (with no preference) lift what the owner says about one subject."""
    if scope not in SCOPES or (preference is not None and preference not in PREFERENCES):
        raise TopicError("unknown_topic")
    target = _check_target(session, scope, target)
    row = session.scalar(
        select(TopicPreference).where(
            TopicPreference.scope == scope, TopicPreference.target == target
        )
    )
    if preference is None:
        if row is not None:
            session.delete(row)
            session.flush()
        return
    if row is None:
        row = TopicPreference(user_id=user_id, scope=scope, target=target)
        session.add(row)
    row.preference = preference
    row.until = until if preference == NOT_NOW else None
    row.origin = origin
    row.updated_at = _now(session)
    session.flush()


def say_not_now(session: Session, user_id: uuid.UUID, area: str) -> bool:
    """Record a "not now" the owner has just given in a conversation, for a life area.
    It only ever closes a subject: a "never" stays, and so does a "not now" that holds.
    Returns whether anything changed."""
    if area not in AREAS:
        return False
    row = session.scalar(
        select(TopicPreference).where(
            TopicPreference.scope == LIFE_AREA, TopicPreference.target == area
        )
    )
    now = _now(session)
    if row is not None:
        holds = row.until is None or row.until > now
        if row.preference == NEVER or (row.preference == NOT_NOW and holds):
            return False
        row.preference, row.until, row.origin, row.updated_at = NOT_NOW, None, CONVERSATION, now
    else:
        session.add(
            TopicPreference(
                user_id=user_id,
                scope=LIFE_AREA,
                target=area,
                preference=NOT_NOW,
                origin=CONVERSATION,
            )
        )
    session.flush()
    return True


def node_names(session: Session, node_ids: frozenset[uuid.UUID]) -> dict[uuid.UUID, str]:
    """The names of the live concepts among these. A deleted one has none (rule 19)."""
    if not node_ids:
        return {}
    found = session.execute(
        select(Node.id, Node.name).where(
            Node.id.in_(node_ids), Node.state == RecordState.ACTIVE.value
        )
    ).all()
    return {node_id: name for node_id, name in found}


def block(session: Session, off: OffLimits | None = None) -> str | None:
    """The Off-limits block of one reply, or None when nothing is off limits."""
    off = off if off is not None else off_limits(session)
    lines = [f"- {AREA_NAMES.get(area, area)}" for area in AREAS if area in off.areas]
    lines += [
        f"- {describe_topic(key)}"
        for key in sorted(off.topic_keys)
        if (parts := topic_parts(key)) is not None and parts[0] not in off.areas
    ]
    lines += [f"- {name}" for name in sorted(node_names(session, off.nodes).values())]
    return "\n".join([HEAD, *lines]) if lines else None


def _closed_nodes(session: Session, node_ids: set[uuid.UUID], off: OffLimits) -> set[uuid.UUID]:
    """The concepts among these that lie in a subject that is off limits: named one by
    one, or drawn in a closed life area, or of a closed kind in its area."""
    if not node_ids:
        return set()
    found = session.execute(
        select(Node.id, Node.type, LifeArea.key, Node.also_in)
        .outerjoin(LifeArea, LifeArea.id == Node.life_area_id)
        .where(Node.id.in_(node_ids))
    ).all()
    closed: set[uuid.UUID] = set()
    for node_id, node_type, home, also_in in found:
        group = GROUP_OF.get(node_type)
        areas = {home or SELF_AREA, *(also_in or [])}
        if node_id in off.nodes or any(
            area in off.areas or (group is not None and f"{area}.{group}" in off.topic_keys)
            for area in areas
        ):
            closed.add(node_id)
    return closed


def closed_nodes(
    session: Session, node_ids: Iterable[uuid.UUID], off: OffLimits | None = None
) -> set[uuid.UUID]:
    """The concepts among these that Ljós may not bring up himself now."""
    off = off if off is not None else off_limits(session)
    return _closed_nodes(session, set(node_ids), off) if off else set()


def names_closed(session: Session, text: str, off: OffLimits | None = None) -> bool:
    """Whether a line of free text names something that is off limits: a closed part
    of life by its name, or a concept that lies in one, by its name or another name
    it goes by. For text code did not build itself (a thread from a summary), before
    Ljós says it unasked. It reads names only; what a line means is beyond it."""
    off = off if off is not None else off_limits(session)
    if not off:
        return False
    areas = set(off.areas) | {parts[0] for key in off.topic_keys if (parts := topic_parts(key))}
    words = {
        word
        for area in areas
        for word in re.split(r"\s+and\s+|\s+", AREA_NAMES.get(area, area).lower())
        if len(word) > 2
    }
    live = {
        node_id: name
        for node_id, name in session.execute(
            select(Node.id, Node.name).where(Node.state == RecordState.ACTIVE.value)
        )
    }
    closed = _closed_nodes(session, set(live), off)
    words |= {live[node_id].lower() for node_id in closed}
    if closed:
        words |= {
            alias.lower()
            for alias in session.scalars(
                select(NodeAlias.alias).where(NodeAlias.node_id.in_(closed))
            )
            # "her" is said of everybody, so it closes nobody.
            if not is_pronoun(alias)
        }
    lowered = text.lower()
    return any(
        re.search(rf"(?<!\w){re.escape(word)}(?!\w)", lowered) for word in words if len(word) > 2
    )


def closed_items(
    session: Session, items: Iterable[Item], off: OffLimits | None = None
) -> frozenset[uuid.UUID]:
    """Which of the items shown to him touch a subject that is off limits: a concept in
    it, a relationship with an end in it, a quote that is evidence for either."""
    off = off if off is not None else off_limits(session)
    if not off:
        return frozenset()
    shown = list(items)
    nodes = {item.id for item in shown if item.kind == handles.NODE}
    edges = {item.id for item in shown if item.kind == handles.EDGE}
    statements = {item.id for item in shown if item.kind == handles.STATEMENT}
    backs: dict[uuid.UUID, set[tuple[str, uuid.UUID]]] = {}
    if statements:
        for statement_id, kind, target_id in session.execute(
            select(Evidence.statement_id, Evidence.target_kind, Evidence.target_id).where(
                Evidence.statement_id.in_(statements)
            )
        ):
            backs.setdefault(statement_id, set()).add((kind, target_id))
    targets = {target for found in backs.values() for target in found}
    all_edges = edges | {target_id for kind, target_id in targets if kind != handles.NODE}
    ends: dict[uuid.UUID, tuple[uuid.UUID, uuid.UUID]] = {}
    if all_edges:
        for edge_id, from_id, to_id in session.execute(
            select(Edge.id, Edge.from_node_id, Edge.to_node_id).where(Edge.id.in_(all_edges))
        ):
            ends[edge_id] = (from_id, to_id)
    all_nodes = (
        nodes
        | {target_id for kind, target_id in targets if kind == handles.NODE}
        | {end for pair in ends.values() for end in pair}
    )
    closed_nodes = _closed_nodes(session, all_nodes, off)
    closed_edges = {edge_id for edge_id, pair in ends.items() if closed_nodes.intersection(pair)}
    closed = (nodes & closed_nodes) | (edges & closed_edges)
    closed |= {
        statement_id
        for statement_id, found in backs.items()
        if any(
            target_id in (closed_nodes if kind == handles.NODE else closed_edges)
            for kind, target_id in found
        )
    }
    return frozenset(closed)
