"""The post-session summary (M20-T3; plan v2 section 9.4, "After a session").

Once a therapy session is committed, a model writes a few paragraphs on what it was
about, from the statements the session gave the atlas and nothing else. Only committed,
live statements are sent: what the owner rejected in review or has deleted since is
never shown to the model (rules 18 and 19).

A prompt is not the enforcement. Code keeps a paragraph only when

- it cites at least one statement, and every handle it cites is one that was shown;
- no handle is written in its text;
- it carries no diagnostic language and no dosing advice (the checks Ljós's replies
  go through);
- it says "therapist" when it rests on something the therapist said, so a therapist's
  remark is never worded as a plain fact about the owner.

A summary with no paragraph left is not stored. What is stored replaces the summary
before it.
"""

import re
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.companion import guard
from atlas.db.models import Segment, Source, Statement
from atlas.domain.generated.vocabulary import SourceKind, SpeakerRole
from atlas.insights.body import STATEMENT, Paragraph, Ref
from atlas.insights.prompts import load_prompt, prompt_version
from atlas.providers.base import ExtractionModel, TextBlock, ToolCall
from atlas.settings import Settings

KIND = "session_summary"
PROMPT, PROMPT_VERSION = "session_summary", 1
PURPOSE = "session_summary"
MAX_PARAGRAPHS = 6
MAX_PARAGRAPH_CHARS = 700
MAX_TOKENS = 2000
SPEAKERS = {
    SpeakerRole.SELF.value: "ME",
    SpeakerRole.THERAPIST.value: "THERAPIST",
    SpeakerRole.OTHER.value: "OTHER",
}
# Why a paragraph was not kept. Codes only; safe to log.
NO_CITATION = "no_citation"
UNKNOWN_CITATION = "citation_of_something_not_shown"
HANDLE_IN_TEXT = "handle_written_in_text"
NOT_ATTRIBUTED = "therapist_not_named"
EMPTY = "empty_text"

TOOL: dict[str, Any] = {
    "name": "session_summary",
    "description": "Give the summary of the session as short paragraphs with their sources.",
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["paragraphs"],
        "properties": {
            "paragraphs": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["text", "cites"],
                    "properties": {
                        "text": {"type": "string"},
                        "cites": {
                            "type": "array",
                            "items": {"type": "string", "description": "A handle such as S4."},
                        },
                    },
                },
            }
        },
    },
}
_HANDLE = re.compile(r"\[?\bS\d+\b\]?")
_THERAPIST = re.compile(r"\btherapist\b", re.IGNORECASE)


@dataclass(frozen=True)
class Shown:
    """One statement as the model is shown it."""

    handle: str
    id: uuid.UUID
    role: str
    kind: str
    text: str


@dataclass(frozen=True)
class Written:
    paragraphs: list[Paragraph]
    # Why each paragraph that was not kept was dropped, as codes.
    dropped: list[str]
    model: str | None = None


def is_session(source: Source) -> bool:
    return source.kind == SourceKind.THERAPY_SESSION.value


def shown_statements(session: Session, source_id: uuid.UUID) -> list[Shown]:
    """The session's live statements, in the order they were said."""
    rows = session.execute(
        select(Statement)
        .join(Segment, Segment.id == Statement.segment_id)
        .where(Statement.source_id == source_id)
        .order_by(Segment.idx, Statement.quote_start_char, Statement.id)
    ).scalars()
    return [
        Shown(f"S{place}", row.id, row.speaker_role, row.kind, row.text)
        for place, row in enumerate(rows, start=1)
    ]


def describe(shown: list[Shown]) -> str:
    return "\n".join(
        f"[{s.handle}] {SPEAKERS.get(s.role, 'OTHER')} ({s.kind}): {s.text}" for s in shown
    )


def check(answer: object, shown: list[Shown]) -> Written:
    """Keep the paragraphs of a model's answer that pass every rule above."""
    by_handle = {s.handle: s for s in shown}
    kept: list[Paragraph] = []
    dropped: list[str] = []
    items = answer.get("paragraphs") if isinstance(answer, dict) else None
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        text = " ".join(str(item.get("text") or "").split())[:MAX_PARAGRAPH_CHARS]
        cites = item.get("cites")
        handles = (
            [str(c).strip().strip("[]").upper() for c in cites] if isinstance(cites, list) else []
        )
        if not text:
            dropped.append(EMPTY)
        elif not handles:
            dropped.append(NO_CITATION)
        elif any(handle not in by_handle for handle in handles):
            dropped.append(UNKNOWN_CITATION)
        elif _HANDLE.search(text):
            dropped.append(HANDLE_IN_TEXT)
        elif errors := guard.language_errors(text):
            dropped.append(errors[0])
        elif any(
            by_handle[h].role == SpeakerRole.THERAPIST.value for h in handles
        ) and not _THERAPIST.search(text):
            dropped.append(NOT_ATTRIBUTED)
        elif len(kept) < MAX_PARAGRAPHS:
            cited = tuple(dict.fromkeys(Ref(STATEMENT, by_handle[h].id) for h in handles))
            kept.append(Paragraph(text=text, cited=cited))
    return Written(kept, dropped)


def write(session: Session, source: Source, model: ExtractionModel, settings: Settings) -> Written:
    """Ask the model for the summary of one session and keep what passes. With nothing
    to summarise no call is made."""
    shown = shown_statements(session, source.id)
    if not shown:
        return Written([], [])
    result = model.call(
        ToolCall(
            settings.insight_model or settings.extraction_model,
            [TextBlock(load_prompt(PROMPT, PROMPT_VERSION))],
            [TextBlock(describe(shown))],
            TOOL,
            max_tokens=MAX_TOKENS,
            purpose=PURPOSE,
            fallbacks=settings.extraction_fallbacks,
            context={
                "shown": [{"handle": s.handle, "role": s.role, "kind": s.kind} for s in shown]
            },
        )
    )
    written = check(result.data, shown)
    return Written(written.paragraphs, written.dropped, result.model)


def version() -> str:
    return prompt_version(PROMPT, PROMPT_VERSION)
