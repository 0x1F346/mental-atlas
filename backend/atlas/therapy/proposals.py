"""Homework proposed after a session (M20-T5; plan v2 section 9.4, "After a session").

Two places a proposal comes from:

- the owner's own statements of kind `intention`: taken by code, as the atlas holds
  them, with no model call;
- what the therapist suggested: found by one model call over the therapist's turns.
  The model must give the exact words it rests on, and code checks that those words
  are in that turn. A suggestion without its words is dropped.

A proposal is only a proposal: it is on no list until the owner takes it, and the
owner can change or refuse it. Running again replaces the proposals nobody has
answered, and never proposes again what the owner has already taken or refused.
"""

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from atlas.companion import guard
from atlas.db.models import HomeworkItem, Segment, Source, Speaker, Statement
from atlas.domain.generated.vocabulary import SpeakerRole, StatementKind
from atlas.insights.prompts import load_prompt, prompt_version
from atlas.pipeline.quotes import locate_quote
from atlas.providers.base import ExtractionModel, TextBlock, ToolCall
from atlas.settings import Settings
from atlas.therapy import homework

KIND = "homework_proposals"
PROMPT, PROMPT_VERSION = "homework_suggestions", 1
PURPOSE = "homework_suggestions"
INTENTION, THERAPIST = "intention", "therapist"
MAX_SUGGESTIONS = 5
MAX_TOKENS = 1500
# Why a suggestion was not kept. Codes only; safe to log.
UNKNOWN_TURN = "turn_not_shown"
NOT_AN_EXCERPT = "quote_not_in_turn"
EMPTY = "empty_text"

TOOL: dict[str, Any] = {
    "name": "homework_suggestions",
    "description": "Give what the therapist suggested the person do before the next session.",
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["suggestions"],
        "properties": {
            "suggestions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["turn", "quote", "text"],
                    "properties": {
                        "turn": {"type": "string", "description": "A handle such as T3."},
                        "quote": {
                            "type": "string",
                            "description": "The therapist's exact words, copied from that turn.",
                        },
                        "text": {"type": "string", "description": "What to do, in a few words."},
                    },
                },
            }
        },
    },
}


@dataclass(frozen=True)
class Turn:
    handle: str
    segment_id: uuid.UUID
    text: str


@dataclass(frozen=True)
class Suggestion:
    text: str
    segment_id: uuid.UUID
    start: int
    end: int


@dataclass(frozen=True)
class Proposed:
    intentions: int
    suggestions: int
    dropped: list[str]
    removed: int
    model: str | None = None


def therapist_turns(session: Session, source_id: uuid.UUID) -> list[Turn]:
    rows = session.scalars(
        select(Segment)
        .join(Speaker, Speaker.id == Segment.speaker_id)
        .where(Segment.source_id == source_id, Speaker.role == SpeakerRole.THERAPIST.value)
        .order_by(Segment.idx)
    )
    return [Turn(f"T{place}", row.id, row.text) for place, row in enumerate(rows, start=1)]


def check(answer: object, turns: list[Turn]) -> tuple[list[Suggestion], list[str]]:
    """Keep the suggestions that rest on words the therapist said."""
    by_handle = {turn.handle: turn for turn in turns}
    kept: list[Suggestion] = []
    dropped: list[str] = []
    items = answer.get("suggestions") if isinstance(answer, dict) else None
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        turn = by_handle.get(str(item.get("turn") or "").strip().strip("[]").upper())
        text = " ".join(str(item.get("text") or "").split())[: homework.MAX_TEXT_CHARS]
        if not text:
            dropped.append(EMPTY)
            continue
        if turn is None:
            dropped.append(UNKNOWN_TURN)
            continue
        span = locate_quote(turn.text, str(item.get("quote") or ""))
        if span is None or span[1] <= span[0]:
            dropped.append(NOT_AN_EXCERPT)
        elif errors := guard.language_errors(text):
            dropped.append(errors[0])
        elif len(kept) < MAX_SUGGESTIONS:
            kept.append(Suggestion(text, turn.segment_id, span[0], span[1]))
    return kept, dropped


def suggest(
    session: Session, source: Source, model: ExtractionModel, settings: Settings
) -> tuple[list[Suggestion], list[str], str | None]:
    """Ask the model what the therapist suggested. With no therapist turn no call is made."""
    turns = therapist_turns(session, source.id)
    if not turns:
        return [], [], None
    result = model.call(
        ToolCall(
            settings.insight_model or settings.extraction_model,
            [TextBlock(load_prompt(PROMPT, PROMPT_VERSION))],
            [TextBlock("\n".join(f"[{turn.handle}] {turn.text}" for turn in turns))],
            TOOL,
            max_tokens=MAX_TOKENS,
            purpose=PURPOSE,
            fallbacks=settings.extraction_fallbacks,
            context={"therapist_turns": [{"handle": t.handle, "text": t.text} for t in turns]},
        )
    )
    kept, dropped = check(result.data, turns)
    return kept, dropped, result.model


def _key(text: str) -> str:
    return " ".join(text.split()).casefold()


def propose(
    session: Session, user_id: uuid.UUID, source: Source, model: ExtractionModel, settings: Settings
) -> Proposed:
    """Write this session's proposals in place of the ones nobody has answered."""
    intentions = session.scalars(
        select(Statement)
        .join(Segment, Segment.id == Statement.segment_id)
        .where(
            Statement.source_id == source.id,
            Statement.speaker_role == SpeakerRole.SELF.value,
            Statement.kind == StatementKind.INTENTION.value,
        )
        .order_by(Segment.idx, Statement.quote_start_char, Statement.id)
    ).all()
    suggestions, dropped, used = suggest(session, source, model, settings)

    removed = session.execute(
        delete(HomeworkItem).where(
            HomeworkItem.from_source_id == source.id, HomeworkItem.state == homework.PROPOSED
        )
    ).rowcount  # type: ignore[attr-defined]
    # What the owner has already taken or refused from this session is not proposed
    # again: known by the statement or the therapist's words it rests on, and by its
    # text for an item whose statement has since been extracted anew.
    answered = session.scalars(
        select(HomeworkItem).where(HomeworkItem.from_source_id == source.id)
    ).all()
    texts = {_key(item.text) for item in answered}
    statements = {item.from_statement_id for item in answered if item.from_statement_id}
    spans = {
        (item.from_segment_id, item.from_quote_start, item.from_quote_end)
        for item in answered
        if item.from_segment_id
    }
    written = {INTENTION: 0, THERAPIST: 0}

    def add(origin: str, text: str, **where: Any) -> None:
        if _key(text) in texts:
            return
        texts.add(_key(text))
        session.add(
            HomeworkItem(
                user_id=user_id,
                text=text,
                state=homework.PROPOSED,
                origin=origin,
                from_source_id=source.id,
                **where,
            )
        )
        written[origin] += 1

    for statement in intentions:
        text = " ".join(statement.text.split())[: homework.MAX_TEXT_CHARS]
        if text and statement.id not in statements:
            add(INTENTION, text, from_statement_id=statement.id)
    for found in suggestions:
        if (found.segment_id, found.start, found.end) not in spans:
            add(
                THERAPIST,
                found.text,
                from_segment_id=found.segment_id,
                from_quote_start=found.start,
                from_quote_end=found.end,
            )
    session.flush()
    return Proposed(written[INTENTION], written[THERAPIST], dropped, removed, used)


def version() -> str:
    return prompt_version(PROMPT, PROMPT_VERSION)
