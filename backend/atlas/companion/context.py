"""What Ljós is given for one reply (plan v2 section 8.3).

Blocks, in order: the standing prompt (cached); the stance and the framework, when the
owner has picked one; his state and the grounding rules; how to answer when he is asked
something; what the atlas holds (the profile brief); last time; now (the latest
check-ins, as numbers); what was found for this message. Every item in them carries a
handle, and the handles are the only things a reply may cite. The atlas blocks share one
token budget; when it is short, what was found for the message is kept and the brief is
cut first.

Then what is off limits, when anything is: the subjects under "not now" or "never".
In the curious state the curiosity block follows: at most two subjects he may ask
about, from the queue (M15). Practices the owner linked to a coping tool are named in a
block of their own (M24-T5).

Not built yet, because their tables are not: what is due and planned events in "now"
(M20 on).
"""

import datetime
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.companion import (
    curiosity,
    experiments,
    frameworks,
    journeys,
    outward,
    practices,
    topics,
)
from atlas.companion.brief import AREA_NAMES, BriefLine, estimate_tokens, read_lines
from atlas.companion.handles import (
    CHECK_IN,
    CONSTELLATION,
    DERIVED,
    EDGE,
    NODE,
    STATEMENT,
    Handles,
)
from atlas.companion.prompts import load_prompt, prompt_version
from atlas.companion.retrieval import Quote, Retrieved
from atlas.db.models import CheckIn, Conversation, ConversationTurn
from atlas.providers.base import ChatMessage, TextBlock

# The standing prompt: the persona. A placeholder the owner has not reviewed (D-096).
STANDING = "persona"
STANDING_VERSION = 1
GROUNDING = "grounding"
GROUNDING_VERSION = 4
# How he answers when he is asked something (D-159). A draft the owner has not reviewed.
ANSWERING = "answering"
ANSWERING_VERSION = 1
# The stances the owner can pick for a conversation (M29-T1). A mirror is the persona
# alone. Each other stance is one more file, sent after the persona; drafts the owner
# has not reviewed (D-118).
MIRROR, COACH, CHALLENGER = "mirror", "coach", "challenger"
STANCES = (MIRROR, COACH, CHALLENGER)
STANCE_FILES = {COACH: ("stance_coach", 1), CHALLENGER: ("stance_challenger", 1)}


def stance_file(stance: str, state: str, first_meeting: bool = False) -> tuple[str, int] | None:
    """The stance file this reply is given, if any. Code, not the prompt, decides when a
    stance is set aside: while Ljós is quiet (a low check-in, or after distress) and in
    the first meeting he is the mirror, whatever the conversation was started as."""
    if state == "quiet" or first_meeting:
        return None
    return STANCE_FILES.get(stance)


# How many of the latest turns are sent as they were said.
RECENT_TURNS = 30
# Tokens, estimated at four characters each, for the atlas blocks together.
ATLAS_BUDGET = 3000

STATE_LINES = {
    "listening": "Your state now: listening. Short replies. Reflect what you heard. Ask little.",
    "curious": "Your state now: curious. The owner has energy; you may ask one open question.",
    "playful": "Your state now: playful. Lighter wording, still brief.",
    "quiet": (
        "Your state now: quiet. Minimal words. Ask nothing about the owner's life. "
        "No exclamation marks."
    ),
}
# Said to the model for the whole of the first meeting (plan v2 section 8.5). Rules for
# this one conversation, not persona text; code enforces the count of questions.
FIRST_MEETING_VERSION = "meeting_v1"
FIRST_MEETING_LINE = (
    "This is your first meeting with the owner. You have introduced yourself and asked "
    "them to tell you about themselves. You know nothing about them yet. Follow what "
    "they offer. Keep to light things: work, what they enjoy, who is around, daily "
    "life. Do not ask for facts one after another. When they have told you a few "
    "things and the talk comes to rest, mark `natural_break`."
)
QUESTIONS_LEFT_LINE = "You may ask at most {left} more question(s) in this meeting."
NO_QUESTIONS_LINE = (
    "You have asked all the questions this meeting allows. Ask nothing more: no "
    "question mark in your reply. Reflect what you heard and leave room."
)
PLAYBACKS_LEFT_LINE = "You may read back at most {left} more note(s) in this conversation."
NO_PLAYBACKS_LINE = (
    "You have read back all the notes this conversation allows. Read none back: set "
    "`play_back` to false on every note."
)
AWAITING_LINE = (
    'Your last message read this note back to the owner: "{note}", about their words '
    '"{span}". Their latest message is their answer. Set `playback_answer`.'
)
RAISED_LINE = (
    "Your last reply raised a new subject with a question. Do not raise another in this "
    "one; follow what the owner says, or ask nothing."
)
# The "Now" block (plan v2 section 8.3): the owner's latest check-ins. By the owner's
# word on 2026-12-08 only the numbers are sent: never the tags and never the note
# (D-098). The wording is a draft the owner has not reviewed.
NOW_VERSION = "now_v1"
NOW_CHECK_INS = 3
NOW_WINDOW = datetime.timedelta(days=7)
NOW_HEAD = (
    "Now. The owner's latest check-ins, newest first: numbers they entered themselves, "
    "from 1 (lowest) to 5 (highest). Each has a handle such as [C1]. You need not "
    "mention them. If your reply does, put the handle in `cited` and never in `text`. "
    "Say only what the numbers say: no cause, no trend, no conclusion, no advice."
)
# What the analysis jobs worked out. Every line carries its label (M18-T5, rule 11).
DERIVED_HEAD = (
    "Worked out from the atlas by analysis. Nobody has said these as they stand here; "
    "each is a guess or an observation, and you word it as one:"
)
DERIVED_LABELS = {
    "hypothesis": "hypothesis: nobody has said this directly",
    "observed": "observed: their therapist has said this; the owner has not",
}
# The constellations that hold what was found (D-137). The wording is a draft the owner
# has not reviewed.
CONSTELLATIONS_VERSION = "constellations_v1"
CONSTELLATIONS_HEAD = (
    "Constellations on the owner's map that hold what was found. A constellation is a "
    "group of concepts the map draws together: a way of arranging the atlas, not "
    "something anybody said. A name or a note marked as the owner's is the owner's own "
    "words about the group. Each has a handle such as [K1]. You need not mention them. "
    "If your reply speaks of one, put the handle in `cited` and never in `text`, and "
    "word what the grouping might mean as a possibility, never as a fact."
)
CONSTELLATION_NAMED_BY = {
    "owner": "named by the owner",
    "theme": "a theme found by analysis; hypothesis: nobody has said this directly",
    "hub": "not named; called after the concept in its middle",
}
# Asked from a card of the atlas (D-149). The wording is a draft the owner has not reviewed.
SUBJECT_VERSION = "subject_v1"
SUBJECT_LINE = (
    'The owner is looking at "{name}" in their atlas and is asking about it. It comes first '
    'under "Found for this message". Take their message to be about it unless it plainly '
    "is not."
)
OPENED_LINE = "You opened this conversation by saying:"
SPEAKERS = {"self": "you said", "therapist": "your therapist said", "other": "someone else said"}


@dataclass(frozen=True)
class Context:
    system: list[TextBlock]
    messages: list[ChatMessage]
    prompt_version: str
    handles: Handles = field(default_factory=Handles)
    # He was told of an appointment within the coming week (plan v2 section 8.7).
    appointment_soon: bool = False
    # A journey the owner asked him to follow ended in the last two weeks (plan v2
    # section 9.8), whether or not this reply may raise it.
    journey_followed: bool = False


def _said(quote: Quote) -> str:
    who = SPEAKERS.get(quote.speaker_role, "said")
    return f'{who}, {quote.said_at.date().isoformat()}: "{quote.quote}"'


def brief_block(lines: list[BriefLine], handles: Handles, budget: int) -> str:
    if not lines:
        return (
            "What the atlas holds: nothing yet. You know nothing about the owner beyond "
            "this conversation."
        )
    out = ["What the atlas holds (a summary; each line is one concept):"]
    area = None
    for line in lines:
        shown = f"- [{handles.handle(NODE, line.node_id, _status(line.text))}] {line.text}"
        if estimate_tokens("\n".join([*out, shown])) > budget:
            break
        if line.area != area:
            area = line.area
            out.append(f"{AREA_NAMES.get(area, area)}:")
        out.append(shown)
    return "\n".join(out)


def _status(described: str) -> str | None:
    """The status in a brief line, which was written as "(type; status; ...)"."""
    for status in ("hypothesis", "observed", "stated", "contested"):
        if f"; {status};" in described:
            return status
    return None


def _node_lines(found: Retrieved, handles: Handles) -> Iterator[str]:
    for node in found.nodes:
        kind = f", {node.kind}" if node.kind else ""
        head = (
            f"- [{handles.handle(NODE, node.id, node.status)}] {node.name} "
            f"({node.type}{kind}; {node.status})"
        )
        yield head + "".join(
            f"\n    [{handles.handle(STATEMENT, q.statement_id)}] {_said(q)}"
            + (" (implied, not said outright)" if q.basis == "implied" else "")
            for q in found.quotes.get(node.id, [])
        )


def _edge_lines(found: Retrieved, handles: Handles) -> Iterator[str]:
    for edge in found.edges:
        ends = (found.names.get(edge.from_id), found.names.get(edge.to_id))
        if None not in ends:
            yield (
                f"- [{handles.handle(EDGE, edge.id, edge.status)}] {ends[0]} {edge.type} {ends[1]} "
                f"({edge.status})"
            )


def _statement_lines(found: Retrieved, handles: Handles) -> Iterator[str]:
    for quote in found.statements:
        yield f"- [{handles.handle(STATEMENT, quote.statement_id)}] {_said(quote)}"


def _derived_lines(found: Retrieved, handles: Handles) -> Iterator[str]:
    if found.derived:
        yield DERIVED_HEAD
    for item in found.derived:
        label = DERIVED_LABELS.get(item.status, DERIVED_LABELS["hypothesis"])
        kind = item.type.replace("_", " ")
        yield f"- [{handles.handle(DERIVED, item.id, item.status)}] {kind} ({label}): {item.name}"


def _constellation_lines(found: Retrieved, handles: Handles) -> Iterator[str]:
    if found.constellations:
        yield CONSTELLATIONS_HEAD
    for group in found.constellations:
        line = (
            f'- [{handles.handle(CONSTELLATION, group.id, "hypothesis")}] "{group.name}" '
            f"({CONSTELLATION_NAMED_BY[group.named_by]}): {', '.join(group.members)}"
        )
        if group.note:
            line += f'\n    The owner\'s note on it: "{group.note}"'
        yield line


# What was found, in the order it is written, each kind until the budget is spent.
SECTIONS: dict[str, Callable[[Retrieved, Handles], Iterator[str]]] = {
    NODE: _node_lines,
    EDGE: _edge_lines,
    STATEMENT: _statement_lines,
    DERIVED: _derived_lines,
    CONSTELLATION: _constellation_lines,
}


def retrieved_block(found: Retrieved, handles: Handles, budget: int) -> str:
    """What was found for a message. What the owner asked about from its card is the first
    of its kind, and its kind is written first, so the budget is never spent before it."""
    if found.empty:
        return "Found for this message: nothing in the atlas is close to it."
    out = ["Found for this message:"]
    # What was said of a connection is with the loose quotes.
    first = {EDGE, STATEMENT} if found.subject_kind == EDGE else {found.subject_kind}
    for kind in sorted(SECTIONS, key=lambda kind: kind not in first):
        for line in SECTIONS[kind](found, handles):
            if estimate_tokens("\n".join([*out, line])) > budget:
                break
            out.append(line)
    return "\n".join(out)


def last_time_block(session: Session, conversation_id: object) -> str | None:
    """The summary of the conversation before this one, and what it left open."""
    previous = session.scalars(
        select(Conversation)
        .where(
            Conversation.id != conversation_id,
            Conversation.summary.is_not(None),
            Conversation.retracted_at.is_(None),
        )
        .order_by(Conversation.started_at.desc())
        .limit(1)
    ).first()
    if previous is None or not previous.summary:
        return None
    lines = [f"Last time ({previous.started_at.date().isoformat()}): {previous.summary}"]
    threads = [str(thread) for thread in previous.open_threads or []]
    if threads:
        lines.append("Left open: " + "; ".join(threads))
    return "\n".join(lines)


def now_block(session: Session, handles: Handles) -> str | None:
    """The owner's latest check-ins as numbers, each with a handle. None when there is
    no recent one: a day without a check-in is simply absent, and never remarked on."""
    now: datetime.datetime | None = session.scalar(select(func.now()))
    assert now is not None
    rows = session.scalars(
        select(CheckIn)
        .where(CheckIn.at >= now - NOW_WINDOW)
        .order_by(CheckIn.at.desc(), CheckIn.id.desc())
        .limit(NOW_CHECK_INS)
    ).all()
    if not rows:
        return None
    lines = [NOW_HEAD]
    for row in rows:
        at = row.at.astimezone(datetime.UTC).strftime("%Y-%m-%d %H:%M UTC")
        parts = [f"mood {row.mood} of 5", f"energy {row.energy} of 5"]
        if row.sleep_hours is not None:
            parts.append(f"slept {row.sleep_hours:g} hours")
        if row.sleep_quality is not None:
            parts.append(f"sleep quality {row.sleep_quality} of 5")
        lines.append(f"- [{handles.handle(CHECK_IN, row.id)}] {at}: {', '.join(parts)}")
    return "\n".join(lines)


def build_context(
    state: str,
    turns: list[ConversationTurn],
    *,
    session: Session | None = None,
    conversation_id: object = None,
    found: Retrieved | None = None,
    first_meeting: bool = False,
    questions_left: int | None = None,
    limits: Sequence[str] = (),
    may_raise: bool = True,
    stance: str = MIRROR,
) -> Context:
    """The blocks for one reply. The turns sent begin with one of the owner's, as the
    model expects; what Ljós said before the owner's first turn is given as a block.
    Without a session only the standing blocks and the turns are built.

    `questions_left` is how many more questions this conversation allows him, when it
    has a limit. `limits` are further lines on what this one reply may do. With
    `may_raise` false this reply may not bring up a subject of his own, so the
    curiosity queue is not offered to him."""
    ordered = sorted(turns, key=lambda turn: turn.idx)
    opened = []
    for turn in ordered:
        if turn.role == "owner":
            break
        opened.append(turn.text)
    recent = ordered[-RECENT_TURNS:]
    while recent and recent[0].role != "owner":
        recent = recent[1:]
    handles = Handles()
    rules = [STATE_LINES[state]]
    if first_meeting:
        rules.append(FIRST_MEETING_LINE)
    if questions_left is not None:
        rules.append(
            QUESTIONS_LEFT_LINE.format(left=questions_left)
            if questions_left > 0
            else NO_QUESTIONS_LINE
        )
    rules.extend(limits)
    subject = found.subject if found is not None else None
    if subject is not None:
        rules.append(SUBJECT_LINE.format(name=subject))
    if opened:
        rules.append(f"{OPENED_LINE}\n" + "\n".join(opened))
    system = [TextBlock(load_prompt(STANDING, STANDING_VERSION), cache=True)]
    stance_used = stance_file(stance, state, first_meeting)
    if stance_used is not None:
        system.append(TextBlock(load_prompt(*stance_used), cache=True))
    # Set aside with the stance, and for the same reasons (D-152).
    lens = frameworks.Framework.NONE
    if session is not None and state != "quiet" and not first_meeting:
        lens = frameworks.chosen(session)
    lens_block = frameworks.block(lens)
    if lens_block is not None:
        system.append(TextBlock(lens_block))
    system.append(
        TextBlock("\n\n".join([*rules, load_prompt(GROUNDING, GROUNDING_VERSION)])),
    )
    # On a hard day he says little, and on the first day he knows nothing to answer from.
    answers = state != "quiet" and not first_meeting
    if answers:
        system.append(TextBlock(load_prompt(ANSWERING, ANSWERING_VERSION)))
    current: str | None = None
    curious: str | None = None
    closed: str | None = None
    ahead: str | None = None
    linked: str | None = None
    after: str | None = None
    followed: str | None = None
    over: str | None = None
    if session is not None:
        # What was found for the message is sized first; the brief gets what is left.
        retrieved = retrieved_block(found or Retrieved(), handles, ATLAS_BUDGET * 2 // 3)
        left = ATLAS_BUDGET - estimate_tokens(retrieved)
        # The brief changes only after a commit, so it is worth caching.
        system.append(TextBlock(brief_block(read_lines(session), handles, left), cache=True))
        last = last_time_block(session, conversation_id)
        if last:
            system.append(TextBlock(last))
        current = now_block(session, handles)
        if current:
            system.append(TextBlock(current))
        closed = topics.block(session)
        if closed:
            system.append(TextBlock(closed))
        ahead = outward.block(session)
        if ahead:
            system.append(TextBlock(ahead))
        # Practices the owner linked to a coping tool (plan v2 section 9.7).
        linked = practices.block(session, handles)
        if linked:
            system.append(TextBlock(linked))
        # The days after a journey, when the owner asked for it and this reply may
        # raise a subject at all (plan v2 section 9.8).
        followed = journeys.block(session)
        after = followed if may_raise else None
        if after:
            system.append(TextBlock(after))
        # An experiment of the owner's that reached its last day (plan v2 section 9.9).
        over = experiments.block(session) if may_raise else None
        if over:
            system.append(TextBlock(over))
        # Only the curious state may use the queue (plan v2 section 8.6), and only in
        # a reply that may raise a subject at all (section 8.5).
        offer = state == "curious" and may_raise
        curious = curiosity.block(session, handles) if offer else None
        if curious:
            system.append(TextBlock(curious))
        system.append(TextBlock(retrieved))
    return Context(
        system=system,
        messages=[ChatMessage(turn.role, turn.text) for turn in recent],
        prompt_version=(
            f"{prompt_version(STANDING, STANDING_VERSION)}+"
            + (f"{prompt_version(*stance_used)}+" if stance_used is not None else "")
            + (f"{frameworks.version(lens)}+" if lens_block is not None else "")
            + f"{prompt_version(GROUNDING, GROUNDING_VERSION)}"
            + (f"+{prompt_version(ANSWERING, ANSWERING_VERSION)}" if answers else "")
            + (f"+{FIRST_MEETING_VERSION}" if first_meeting else "")
            + (f"+{SUBJECT_VERSION}" if subject is not None else "")
            + (f"+{NOW_VERSION}" if current else "")
            + (f"+{CONSTELLATIONS_VERSION}" if found and found.constellations else "")
            + (f"+{topics.VERSION}" if closed else "")
            + (f"+{curiosity.VERSION}" if curious else "")
            + (f"+{outward.VERSION}" if ahead else "")
            + (f"+{practices.VERSION}" if linked else "")
            + (f"+{journeys.VERSION}" if after else "")
            + (f"+{experiments.VERSION}" if over else "")
        ),
        handles=handles,
        appointment_soon=ahead is not None,
        journey_followed=followed is not None,
    )
