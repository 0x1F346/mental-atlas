"""The return greeting (plan v2 section 8.9, M12-T5).

Built by code from facts, in this order of preference:

1. something the owner said they were about to do, now past;
2. an open thread from the last conversation;
3. something new on the map since they last looked;
4. a plain hello.

After a long gap the greeting offers a choice, to catch up or to pick up where things
were, and holds the fact back for the second. No greeting says how long the owner was
away, and none reproaches: the lines are fixed, the only free text in them is a
concept's name or a thread from his own summary, and every greeting is put through the
reproach check before it is used (plan v2 section 8.7). Nothing here calls a model.

The lines are a draft by Claude Code and are not reviewed by the owner (D-097), except
the plain hello and the long-gap line, which are the owner's own from docs/LJOS.md 7.
"""

import datetime
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.companion import conversations, guard, threads, topics
from atlas.db.models import CompanionState, Conversation, ConversationTurn, Node
from atlas.domain.generated.vocabulary import NodeType, RecordState, Status

VERSION = "greeting_v1"
EVENT, THREAD, NEW, HELLO, CHOICE, CATCH_UP = (
    "event", "thread", "new_on_map", "hello", "choice", "catch_up",
)  # fmt: skip
# Away this long, the owner is offered a choice instead of a question. Never shown.
LONG_GAP = datetime.timedelta(days=14)
# With no earlier conversation to count from, a planned occasion this recent qualifies.
RECENT = datetime.timedelta(days=14)

HELLO_LINE = "Good to see you."
CHOICE_LINE = "Good to see you. Want to catch up, or pick up where we left off?"
EVENT_LINE = "Good to see you. You told me about {name}. How did it go?"
THREAD_LINE = "Good to see you. Last time we left something open: {thread}. Want to pick it up?"
NEW_ONE_LINE = (
    "Good to see you. There is something new in your atlas since you last looked: {name}."
)
NEW_MANY_LINE = (
    "Good to see you. There is more in your atlas since you last looked: {name} and {more} more."
)
CATCH_UP_LINE = "I would like to hear what has been happening. Start wherever you like."
# The greetings that ask the owner something. Only these open a conversation as his
# first turn, so that the reply to the owner's answer knows what was asked.
ASKING = frozenset({EVENT, THREAD, CATCH_UP})


@dataclass(frozen=True)
class Greeting:
    kind: str
    text: str
    # What the greeting rests on, as the turns store citations.
    cited: list[dict[str, str]] = field(default_factory=list)
    # After a long gap: what "pick up where we left off" would open with.
    pick_up: "Greeting | None" = None

    @property
    def asks(self) -> bool:
        return self.kind in ASKING


PLAIN = Greeting(HELLO, HELLO_LINE)


def _date(value: Any) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _last_conversation(session: Session) -> tuple[Conversation, datetime.datetime] | None:
    """The latest conversation in which the owner said something, and when it was last
    spoken in."""
    row = session.execute(
        select(Conversation, func.max(ConversationTurn.created_at))
        .join(ConversationTurn, ConversationTurn.conversation_id == Conversation.id)
        .where(ConversationTurn.role == conversations.OWNER, Conversation.retracted_at.is_(None))
        .group_by(Conversation.id)
        .order_by(func.max(ConversationTurn.created_at).desc())
        .limit(1)
    ).first()
    return (row[0], row[1]) if row else None


def _past_plan(session: Session, today: datetime.date, since: datetime.date) -> Greeting | None:
    """A planned occasion the owner told of, whose day has come and gone since `since`.
    Never one in a subject the owner has put off limits."""
    found: tuple[datetime.date, Node] | None = None
    planned = session.scalars(
        select(Node).where(
            Node.type == NodeType.EVENT.value,
            Node.state == RecordState.ACTIVE.value,
            # "You told me" is true only of what the owner has named: not of a guess,
            # and not of something only the therapist has named (rule 11).
            Node.status == Status.STATED.value,
            Node.is_system.is_(False),
        )
    ).all()
    closed = topics.closed_nodes(session, [node.id for node in planned])
    for node in planned:
        if node.id in closed:
            continue
        attributes = node.attributes or {}
        when = _date(attributes.get("when"))
        if attributes.get("occurrence") != "planned" or attributes.get("precision") != "day":
            continue
        if when is None or not since <= when < today:
            continue
        if found is None or when > found[0]:
            found = (when, node)
    if found is None:
        return None
    node = found[1]
    return Greeting(
        EVENT, EVENT_LINE.format(name=node.name), [{"kind": "node", "id": str(node.id)}]
    )


def _open_thread(session: Session, conversation: Conversation | None) -> Greeting | None:
    for thread in threads.open_threads(session, conversation):
        return Greeting(THREAD, THREAD_LINE.format(thread=thread))
    return None


def _new_on_map(session: Session, seen_at: datetime.datetime | None) -> Greeting | None:
    if seen_at is None:
        return None
    nodes = session.scalars(
        select(Node)
        .where(
            Node.created_at > seen_at,
            Node.state == RecordState.ACTIVE.value,
            Node.type != NodeType.UNSORTED.value,
            Node.is_system.is_(False),
        )
        .order_by(Node.evidence_count.desc(), Node.created_at.desc())
    ).all()
    # He does not point at what the owner has put off limits.
    closed = topics.closed_nodes(session, [node.id for node in nodes])
    nodes = [node for node in nodes if node.id not in closed]
    # A guess is not named here: the line has no room to say that it is one (rule 11).
    # It still counts among what is new, and the map shows it with its label.
    known = [node for node in nodes if node.status != Status.HYPOTHESIS.value]
    if not known:
        return None
    first = known[0]
    text = (
        NEW_ONE_LINE.format(name=first.name)
        if len(nodes) == 1
        else NEW_MANY_LINE.format(name=first.name, more=len(nodes) - 1)
    )
    return Greeting(NEW, text, [{"kind": "node", "id": str(first.id)}])


def _safe(greeting: Greeting | None) -> Greeting | None:
    """A greeting that reproaches is not used, whatever it was built from."""
    if greeting is None or guard.reproaches(greeting.text):
        return None
    return greeting


def build(session: Session, now: datetime.datetime | None = None) -> Greeting:
    """The greeting for the owner of this session, as things stand now."""
    now = now or session.scalar(select(func.now()))
    assert now is not None
    today = now.date()
    last = _last_conversation(session)
    conversation = last[0] if last else None
    since = conversation.started_at.date() if conversation else today - RECENT
    seen_at = session.scalar(select(CompanionState.map_seen_at))

    fact = (
        _safe(_past_plan(session, today, since))
        or _safe(_open_thread(session, conversation))
        or _safe(_new_on_map(session, seen_at))
    )
    if last is not None and now - last[1] >= LONG_GAP:
        # A choice, and no word about how long it has been.
        return Greeting(CHOICE, CHOICE_LINE, pick_up=fact if fact and fact.asks else None)
    return fact or PLAIN


def opening(session: Session, asked: str | None) -> Greeting | None:
    """What Ljós opens a new conversation with, for the opening the owner asked for.
    None when the conversation begins with the owner."""
    if asked not in ("greeting", "pick_up", "catch_up"):
        return None
    greeting = build(session)
    if asked == "catch_up":
        return Greeting(CATCH_UP, CATCH_UP_LINE) if greeting.kind == CHOICE else None
    if greeting.kind == CHOICE:
        greeting = greeting.pick_up if asked == "pick_up" and greeting.pick_up else PLAIN
    return greeting if greeting.asks else None


def store(session: Session, conversation: Conversation, greeting: Greeting) -> ConversationTurn:
    return conversations.add_turn(
        session,
        conversation,
        conversations.LJOS,
        greeting.text,
        prompt_version=VERSION,
        cited=greeting.cited,
    )
