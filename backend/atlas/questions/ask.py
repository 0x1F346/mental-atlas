"""Writing questions about one source, after it is in the atlas (D-148).

The model is shown what was said and the part of the atlas it touches, and may ask what
would make that clearer, or nothing. Code keeps a question only when it is about a
concept it was shown, touches nothing the owner has put off limits, and passes the
language rules every line to the owner passes. Beside Curiosity, which code works out
from what the whole atlas knows least about, and which Ljós words in a conversation.

Worker only. A question is never evidence, and its text is never logged.
"""

import re
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from atlas.companion import curiosity, frameworks, guard, topics
from atlas.db.models import CompanionState, FollowUpQuestion, Run, Source
from atlas.domain.generated.vocabulary import SourceKind
from atlas.domain.text import collapse_whitespace
from atlas.graph.store import GraphNode, InMemoryGraphStore, load_graph
from atlas.insights import summary
from atlas.insights.prompts import load_prompt, prompt_version
from atlas.providers.base import ExtractionModel, TextBlock, ToolCall
from atlas.questions.store import MAX_QUESTION_CHARS, OPEN, may_be_shown
from atlas.settings import Settings

KIND = "questions"
PROMPT, PROMPT_VERSION = "questions", 1
PURPOSE = "questions"
MAX_TOKENS = 2000
# Not a target: the prompt asks for few or none. This only stops a runaway answer.
MOST_QUESTIONS = 10
# How much of the atlas, and of what was asked before, one call shows.
MOST_CONCEPTS = 60
MOST_ASKED = 40
# What the owner sat down to say. An answer is left out, or questions would never end;
# a conversation, because Ljós asks there himself; old diaries, because they come in bulk.
ASKED_ABOUT = frozenset(
    {
        SourceKind.THERAPY_SESSION.value,
        SourceKind.VOICE_NOTE.value,
        SourceKind.JOURNAL.value,
        SourceKind.NOTE.value,
    }
)
TIERS = {
    "light": curiosity.LIGHT,
    "feelings": curiosity.FEELINGS,
    "sensitive": curiosity.SENSITIVE,
}
# Why a question was not kept. Codes only; safe to log.
EMPTY = "empty_text"
ABOUT_NOTHING = "about_nothing_shown"
HANDLE_IN_TEXT = "handle_in_text"
TOO_SENSITIVE = "sensitive_tier_closed"
OFF_LIMITS = "off_limits"
REPEATED = "asked_before"

_HANDLE = re.compile(r"\[?\b[NS]\d+\b\]?")

TOOL: dict[str, Any] = {
    "name": "ask_questions",
    "description": "Ask the person what would make this part of their atlas clearer, or nothing.",
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["questions"],
        "properties": {
            "questions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["text", "about", "tier"],
                    "properties": {
                        "text": {"type": "string", "description": "One open question."},
                        "about": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Handles of the concepts it is about: N2, N5.",
                        },
                        "tier": {"type": "string", "enum": list(TIERS)},
                    },
                },
            }
        },
    },
}


@dataclass(frozen=True)
class Question:
    text: str
    node_ids: tuple[uuid.UUID, ...]


@dataclass(frozen=True)
class Asked:
    kept: int
    # Why each question that was not kept was dropped, as codes.
    dropped: list[str]
    model: str | None = None
    # Which prompts were sent, when any were.
    prompts: str | None = None


def is_asked_about(source: Source) -> bool:
    return source.kind in ASKED_ABOUT


def ask(
    session: Session,
    user_id: uuid.UUID,
    source: Source,
    run: Run,
    model: ExtractionModel,
    settings: Settings,
) -> Asked:
    """Write this source's questions in place of the ones still open. What the owner has
    answered or put away stays, and is not asked again."""
    said = summary.shown_statements(session, source.id)
    concepts = _concepts(session, load_graph(session, with_evidence=True), source.id)
    if not said or not concepts:
        _forget_open(session, source)
        return Asked(0, [])
    # Everything asked before, but for what is about to be replaced.
    before = list(
        session.scalars(
            select(FollowUpQuestion)
            .where(or_(FollowUpQuestion.source_id != source.id, FollowUpQuestion.state != OPEN))
            .order_by(FollowUpQuestion.created_at.desc())
        )
    )
    shown_before = [question.text for question in may_be_shown(session, before)[:MOST_ASKED]]
    # The framework the owner has picked for Ljós shapes what is asked as well (D-152).
    lens = frameworks.chosen(session)
    lens_block = frameworks.block(lens)
    result = model.call(
        ToolCall(
            settings.insight_model or settings.extraction_model,
            [
                TextBlock(load_prompt(PROMPT, PROMPT_VERSION)),
                *([TextBlock(lens_block)] if lens_block is not None else []),
            ],
            [TextBlock(_render(source, said, concepts, shown_before))],
            TOOL,
            max_tokens=MAX_TOKENS,
            purpose=PURPOSE,
            fallbacks=settings.extraction_fallbacks,
            context={
                "concepts": {
                    handle: {"type": node.type, "name": node.name}
                    for handle, node in concepts.items()
                }
            },
        )
    )
    questions, dropped = check(session, result.data, concepts, [q.text for q in before])
    # Only now, so that the owner can answer the old ones while the model is thinking.
    _forget_open(session, source)
    session.add_all(
        FollowUpQuestion(
            user_id=user_id,
            source_id=source.id,
            run_id=run.id,
            text=question.text,
            node_ids=list(question.node_ids),
        )
        for question in questions
    )
    session.flush()
    used = prompt_version(PROMPT, PROMPT_VERSION)
    if lens_block is not None:
        used += f"+{frameworks.version(lens)}"
    return Asked(len(questions), dropped, result.model, used)


def _forget_open(session: Session, source: Source) -> None:
    session.execute(
        delete(FollowUpQuestion).where(
            FollowUpQuestion.source_id == source.id, FollowUpQuestion.state == OPEN
        )
    )


def _concepts(
    session: Session, graph: InMemoryGraphStore, source_id: uuid.UUID
) -> dict[str, GraphNode]:
    """What this source speaks of and then what is joined to it, by handle. The owner's
    own concept is left out, and so is whatever they have put off limits."""
    spoken_of = [node for node in graph.nodes() if source_id in graph.sources(node.id)]
    near = [joined.node for node in spoken_of for joined in graph.neighbours(node.id)]
    found = {node.id: node for node in [*spoken_of, *near] if not node.is_self}
    closed = topics.closed_nodes(session, found)
    shown = [node for node in found.values() if node.id not in closed][:MOST_CONCEPTS]
    return {f"N{place}": node for place, node in enumerate(shown, start=1)}


def _render(
    source: Source,
    said: list[summary.Shown],
    concepts: Mapping[str, GraphNode],
    before: list[str],
) -> str:
    handles = [
        f"[{handle}] {node.type}: {node.name}. {node.description or ''}".rstrip()
        for handle, node in concepts.items()
    ]
    return "\n".join(
        [
            f"Said on {source.occurred_at.date().isoformat()}:",
            summary.describe(said),
            "",
            "What their atlas holds about it:",
            *handles,
            "",
            "Asked before:",
            *([f"- {text}" for text in before] or ["(nothing)"]),
            "",
            "Ask what would help, or nothing.",
        ]
    )


def _key(text: str) -> str:
    return re.sub(r"\W+", " ", text).strip().casefold()


def check(
    session: Session, answer: object, concepts: Mapping[str, GraphNode], before: list[str]
) -> tuple[list[Question], list[str]]:
    """Keep the questions of a model's answer that pass every rule above."""
    off = topics.off_limits(session)
    sensitive_open = bool(session.scalar(select(CompanionState.sensitive_tiers_opened)))
    seen = {_key(text) for text in before}
    kept: list[Question] = []
    dropped: list[str] = []
    items = answer.get("questions") if isinstance(answer, dict) else None
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        text = collapse_whitespace(str(item.get("text") or ""))
        about = item.get("about")
        handles = [str(h).strip("[] ").upper() for h in about] if isinstance(about, list) else []
        nodes = dict.fromkeys(concepts[handle].id for handle in handles if handle in concepts)
        # A tier it does not name is taken for the most sensitive.
        tier = TIERS.get(str(item.get("tier")), curiosity.SENSITIVE)
        if not text or len(text) > MAX_QUESTION_CHARS:
            dropped.append(EMPTY)
        elif not nodes:
            dropped.append(ABOUT_NOTHING)
        elif _HANDLE.search(text):
            dropped.append(HANDLE_IN_TEXT)
        elif tier == curiosity.SENSITIVE and not sensitive_open:
            dropped.append(TOO_SENSITIVE)
        elif errors := guard.language_errors(text):
            dropped.append(errors[0])
        elif topics.names_closed(session, text, off):
            dropped.append(OFF_LIMITS)
        elif _key(text) in seen:
            dropped.append(REPEATED)
        elif len(kept) < MOST_QUESTIONS:
            seen.add(_key(text))
            kept.append(Question(text, tuple(nodes)))
    return kept, dropped
