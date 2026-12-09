"""A conversation as a source (M10, plan v2 sections 4 and 6).

A conversation with Ljós has one `chat` source, which grows. Only the owner's turns
become segments; a turn of Ljós never does, so his words can never be quoted as
evidence (rule 13). The worker turns new owner turns into segments and runs the
pipeline on them as a batch: a range of segments carried on every run of the batch.

At most one batch of a source is uncommitted. When more turns arrive before the owner
has reviewed it, the next batch covers the same segments and the new ones, and
replaces it; the owner's decisions are carried over by the review's own rule.
"""

import datetime
import uuid
from dataclasses import dataclass

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from atlas.db import atlas_store
from atlas.db.models import Conversation, ConversationTurn, Job, Run, Segment, Source, Speaker
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import SourceKind, SourceStatus, SpeakerRole
from atlas.pipeline import memory, queue
from atlas.pipeline.runner import StageContext
from atlas.pipeline.speakers import apply_roles
from atlas.pipeline.stages import REMATCH, Defer, Next, Outcome, Stage, Wait

OWNER = "owner"
SPEAKER_LABEL = "owner"
# A conversation that has been quiet this long is batched (plan v2 section 4, step 7).
PAUSE_SECONDS = 120.0
# Stages that write the atlas for a batch; a new batch waits for them to finish.
WRITING = (Stage.COMMIT.value, Stage.EMBED.value, Stage.PLACE.value)
# Stages that only propose; a new batch replaces them.
PROPOSING = (Stage.STATEMENTS.value, Stage.CONCEPTS.value)
BUSY_RETRY_SECONDS = 10.0


def source_title(started_at: datetime.datetime) -> str:
    return f"Conversation with Ljós, {started_at.date().isoformat()}"


def ensure_source(session: Session, conversation: Conversation) -> Source:
    """The conversation's `chat` source, made on its first owner turn."""
    if conversation.retracted_at is not None:
        raise ValueError("conversation_retracted")
    if conversation.source_id is not None:
        source = session.get(Source, conversation.source_id)
        if source is not None:
            return source
    source = Source(
        user_id=conversation.user_id,
        kind=SourceKind.CHAT.value,
        title=source_title(conversation.started_at),
        occurred_at=conversation.started_at,
        status=SourceStatus.OPEN.value,
        metadata_={"conversation_id": str(conversation.id)},
    )
    session.add(source)
    session.flush()
    conversation.source_id = source.id
    session.flush()
    return source


def queue_batch(session: Session, conversation: Conversation, *, delay_seconds: float) -> None:
    """Ask the worker to batch the conversation's new owner turns after a delay.

    A request still waiting is replaced, so a conversation that keeps going is batched
    once, two minutes after its last turn, and at once when it ends or at a break.
    """
    source = ensure_source(session, conversation)
    session.execute(
        update(Job)
        .where(Job.source_id == source.id, Job.stage == Stage.CHAT.value, Job.status == "queued")
        .values(status="failed", error="cancelled")
    )
    queue.enqueue(session, source.user_id, source.id, Stage.CHAT, delay_seconds=delay_seconds)


def request_batch(user_id: uuid.UUID, conversation_id: uuid.UUID, *, delay_seconds: float) -> None:
    """Called by the API after an owner turn or at a conversation's end. It makes the
    source if need be and queues the batch; the worker does everything else.

    This is the capture path, as an upload is: it writes a source row and a job with the
    application's own session, never layers 2 to 4, and not as the companion.
    """
    with user_session(user_id) as session:
        conversation = session.get(Conversation, conversation_id)
        if conversation is None or conversation.retracted_at is not None:
            # A conversation whose source the owner deleted is not ingested again.
            return
        spoke = session.scalar(
            select(func.count())
            .select_from(ConversationTurn)
            .where(
                ConversationTurn.conversation_id == conversation_id,
                ConversationTurn.role == OWNER,
            )
        )
        if spoke:
            queue_batch(session, conversation, delay_seconds=delay_seconds)


def committed_through(session: Session, source_id: uuid.UUID) -> int:
    """The index after the last segment a committed batch covers; 0 when none is.

    A commit that sent its batch back to matching wrote nothing, so it does not count.
    """
    last = session.scalar(
        select(func.max(Run.segment_to)).where(
            Run.source_id == source_id,
            Run.kind == Stage.COMMIT.value,
            Run.status == "succeeded",
            or_(Run.usage.is_(None), ~Run.usage.has_key(REMATCH)),
        )
    )
    return 0 if last is None else int(last) + 1


def _speaker(session: Session, source: Source) -> Speaker:
    speaker = session.scalar(select(Speaker).where(Speaker.source_id == source.id))
    if speaker is None:
        speaker = Speaker(user_id=source.user_id, source_id=source.id, provider_label=SPEAKER_LABEL)
        session.add(speaker)
        session.flush()
        # The speaker is the owner because the turn's role says so; no model is asked.
        apply_roles(
            session, source.user_id, [speaker], {SPEAKER_LABEL: SpeakerRole.SELF}, "chat", 1.0
        )
    return speaker


def add_segments(session: Session, source: Source) -> int:
    """Make a segment for every owner turn that has none yet. Returns how many.

    Only rows with the role `owner` are read, so a turn of Ljós cannot become one.
    """
    turns = session.scalars(
        select(ConversationTurn)
        .join(Conversation, Conversation.id == ConversationTurn.conversation_id)
        .where(
            Conversation.source_id == source.id,
            ConversationTurn.role == OWNER,
            ConversationTurn.segment_id.is_(None),
        )
        .order_by(ConversationTurn.idx)
    ).all()
    if not turns:
        return 0
    speaker = _speaker(session, source)
    last = session.execute(
        select(Segment.idx, Segment.end_char)
        .where(Segment.source_id == source.id)
        .order_by(Segment.idx.desc())
        .limit(1)
    ).first()
    idx, offset = (last.idx + 1, last.end_char + 1) if last else (0, 0)
    for turn in turns:
        segment = Segment(
            user_id=source.user_id,
            source_id=source.id,
            speaker_id=speaker.id,
            idx=idx,
            start_ms=None,
            end_ms=None,
            start_char=offset,
            end_char=offset + len(turn.text),
            text=turn.text,
        )
        session.add(segment)
        session.flush()
        turn.segment_id = segment.id
        idx += 1
        offset += len(turn.text) + 1
    session.flush()
    return len(turns)


def _settled_status(session: Session, source: Source, start: int) -> SourceStatus:
    """What the source shows when a chat job found nothing new to do."""
    waiting = session.scalar(
        select(func.count())
        .select_from(Run)
        .where(
            Run.source_id == source.id,
            Run.kind == Stage.CONCEPTS.value,
            Run.status == "succeeded",
            Run.segment_from == start,
        )
    )
    if waiting:
        return SourceStatus.NEEDS_REVIEW
    return SourceStatus.READY if start > 0 else SourceStatus.OPEN


def chat_stage(ctx: StageContext) -> Outcome:
    """Turn the conversation's new owner turns into segments and start their batch."""
    session, source = ctx.session, ctx.source
    others = session.scalars(
        select(Job.stage).where(
            Job.source_id == source.id,
            Job.id != ctx.job.id,
            Job.status.in_(["queued", "running"]),
            ~Job.payload.has_key(queue.TRIAL_KEY),
        )
    ).all()
    if any(stage in WRITING for stage in others):
        # The batch before is being written to the atlas. Let it finish first.
        return Defer(BUSY_RETRY_SECONDS)

    # A conversation that has ended gets its summary, once, for the next one's context.
    for conversation in session.scalars(
        select(Conversation).where(
            Conversation.source_id == source.id,
            Conversation.ended_at.is_not(None),
            Conversation.summary.is_(None),
        )
    ):
        memory.summarise(
            session, conversation, ctx.providers.conversation, ctx.settings, ctx.run.id
        )

    added = add_segments(session, source)
    start = committed_through(session, source.id)
    last = session.scalar(select(func.max(Segment.idx)).where(Segment.source_id == source.id))
    in_flight = any(stage in PROPOSING for stage in others)
    if last is None or last < start or (added == 0 and not in_flight and not _stale(ctx, start)):
        # Nothing new since the last batch.
        return Wait(_settled_status(session, source, start))

    # A batch not yet committed is replaced by one that also covers the new turns.
    session.execute(
        update(Job)
        .where(
            Job.source_id == source.id,
            Job.id != ctx.job.id,
            Job.stage.in_(PROPOSING),
            Job.status.in_(["queued", "running"]),
            ~Job.payload.has_key(queue.TRIAL_KEY),
        )
        .values(status="failed", error="cancelled", locked_at=None, locked_by=None)
    )
    superseded = session.scalars(
        select(Run.id).where(
            Run.source_id == source.id,
            Run.kind.in_(PROPOSING),
            Run.trial_id.is_(None),
            Run.segment_from >= start,
            Run.status != "retracted",
        )
    ).all()
    for run_id in superseded:
        atlas_store.retract_run(session, run_id)
    # The range goes on this run; the runner hands it to every later stage of the batch.
    ctx.run.segment_from, ctx.run.segment_to = start, int(last)
    return Next(Stage.STATEMENTS, usage={"segments": int(last) - start + 1, "new": added})


def _stale(ctx: StageContext, start: int) -> bool:
    """Segments after the last commit that no live proposal covers: a reprocess, or a
    batch that failed, left them waiting."""
    covered = ctx.session.scalar(
        select(func.max(Run.segment_to)).where(
            Run.source_id == ctx.source.id,
            Run.kind == Stage.CONCEPTS.value,
            Run.status == "succeeded",
            Run.trial_id.is_(None),
            Run.segment_from == start,
        )
    )
    last = ctx.session.scalar(
        select(func.max(Segment.idx)).where(Segment.source_id == ctx.source.id)
    )
    return last is not None and (covered is None or covered < last)


@dataclass(frozen=True)
class Spoken:
    """One line of a conversation as the chat statements pass sees it."""

    role: str  # "owner" or "ljos"
    text: str
    # The owner's segment index; None for a turn of Ljós, which has no segment.
    segment_idx: int | None


def conversation_lines(session: Session, source_id: uuid.UUID, upto: int) -> list[Spoken]:
    """The conversation up to the segment `upto`, Ljós's turns included as context."""
    rows = session.execute(
        select(ConversationTurn.role, ConversationTurn.text, Segment.idx)
        .join(Conversation, Conversation.id == ConversationTurn.conversation_id)
        .outerjoin(Segment, Segment.id == ConversationTurn.segment_id)
        .where(Conversation.source_id == source_id)
        .order_by(Conversation.started_at, ConversationTurn.idx)
    ).all()
    lines: list[Spoken] = []
    for role, text, idx in rows:
        if role == OWNER:
            if idx is None or idx > upto:
                break
            lines.append(Spoken(OWNER, text, idx))
        else:
            lines.append(Spoken("ljos", text, None))
    # A reply after the batch's last owner turn says nothing about what the owner meant.
    while lines and lines[-1].role != OWNER:
        lines.pop()
    return lines


def render_conversation(lines: list[Spoken], occurred_at: datetime.datetime) -> str:
    out = [f"Conversation. Date: {occurred_at.date().isoformat()}.", ""]
    for line in lines:
        if line.segment_idx is None:
            out.append(f"LJOS (context only, never a statement): {line.text}")
        else:
            out.append(f"[S{line.segment_idx}] ME: {line.text}")
    return "\n".join(out)
