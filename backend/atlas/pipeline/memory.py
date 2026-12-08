"""What the worker does for the companion's memory (M11, M12): ties his notes to
committed statements, carries the owner's answer to a playback onto the statement as
their verdict, and writes a conversation's summary when it has ended.

The companion's own requests never do this; they cannot write the atlas or a run.
"""

import uuid
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from atlas.companion.prompts import load_prompt, prompt_version
from atlas.db.models import (
    CompanionNote,
    Conversation,
    ConversationTurn,
    Segment,
    Statement,
    StatementReview,
)
from atlas.logging import get_logger
from atlas.pipeline.quotes import overlap_ratio
from atlas.providers.base import ChatMessage, ConversationModel, ConversationRequest, TextBlock
from atlas.settings import Settings

log = get_logger("atlas.pipeline.memory")

SUMMARY = "summary"
SUMMARY_VERSION = 1
MAX_THREADS = 3
MAX_SUMMARY_CHARS = 1200
SUMMARY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["summary", "open_threads"],
    "properties": {
        "summary": {"type": "string"},
        "open_threads": {"type": "array", "items": {"type": "string"}},
    },
}
# A note and a statement are about the same words when their spans overlap this much.
SAME_WORDS = 0.3


def link_notes(session: Session, source_id: uuid.UUID) -> int:
    """Tie each provisional note of this source's conversation to the committed
    statement that quotes the same words of the same turn. Returns how many."""
    rows = session.execute(
        select(CompanionNote, Segment)
        .join(ConversationTurn, ConversationTurn.id == CompanionNote.turn_id)
        .join(Segment, Segment.id == ConversationTurn.segment_id)
        .where(
            Segment.source_id == source_id,
            # A note whose statement a reprocess took away is looked at again.
            or_(
                CompanionNote.state == "provisional",
                and_(CompanionNote.state == "linked", CompanionNote.statement_id.is_(None)),
            ),
        )
    ).all()
    linked = 0
    for note, segment in rows:
        best: tuple[float, uuid.UUID] | None = None
        for statement in session.scalars(
            select(Statement).where(Statement.segment_id == segment.id)
        ):
            local = (
                statement.quote_start_char - segment.start_char,
                statement.quote_end_char - segment.start_char,
            )
            score = overlap_ratio((note.quote_start, note.quote_end), local)
            if score >= SAME_WORDS and (best is None or score > best[0]):
                best = (score, statement.id)
        if best is None:
            note.state = "provisional"
            continue
        note.state, note.statement_id = "linked", best[1]
        linked += 1
        if note.verdict is not None:
            # The owner answered when the note was read back. That answer is their
            # verdict on the statement the pipeline made of the same words.
            session.add(
                StatementReview(
                    user_id=note.user_id,
                    statement_id=best[1],
                    verdict=note.verdict,
                    correction_turn_id=note.verdict_turn_id if note.verdict == "wrong" else None,
                    origin="playback",
                )
            )
    session.flush()
    return linked


def summarise(
    session: Session,
    conversation: Conversation,
    model: ConversationModel,
    settings: Settings,
    run_id: uuid.UUID,
) -> bool:
    """Write the summary and open threads of a conversation that has ended. A failure
    leaves it without one and never fails the batch. Returns whether one was written."""
    turns = session.scalars(
        select(ConversationTurn)
        .where(ConversationTurn.conversation_id == conversation.id)
        .order_by(ConversationTurn.idx)
    ).all()
    if not any(turn.role == "owner" for turn in turns):
        return False
    said = "\n".join(f"{'ME' if t.role == 'owner' else 'LJOS'}: {t.text}" for t in turns)
    try:
        answer = model.complete(
            ConversationRequest(
                model=settings.summary_model or settings.small_model,
                system=[TextBlock(load_prompt(SUMMARY, SUMMARY_VERSION))],
                messages=[ChatMessage("owner", said)],
                max_tokens=600,
                purpose="summary",
                context={"turns": len(turns)},
                schema=SUMMARY_SCHEMA,
            )
        )
        data = answer.data or {}
        summary = str(data["summary"]).strip()[:MAX_SUMMARY_CHARS]
        threads = [str(t).strip()[:200] for t in data.get("open_threads") or [] if str(t).strip()]
    except Exception as error:
        # The kind of error only; a summary can be written at the next reprocess.
        log.warning("conversation.summary_failed", error=type(error).__name__)
        return False
    if not summary:
        return False
    conversation.summary = summary
    conversation.open_threads = threads[:MAX_THREADS]
    conversation.summary_run_id = run_id
    session.flush()
    log.info(
        "conversation.summarised",
        conversation_id=str(conversation.id),
        prompt=prompt_version(SUMMARY, SUMMARY_VERSION),
        threads=len(conversation.open_threads),
    )
    return True
