"""Asking what in the atlas is no longer right, after a source is read (D-147).

The model is shown the source's statements and the part of the atlas they touch, and
may propose changes to it, or none. Code keeps only the ones the owner could make
themselves: each is tried and undone here, so nothing reaches the review window that
could not be done. Nothing is changed; the owner decides in the review.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select

from atlas.db.models import Edge
from atlas.domain.generated.vocabulary import RecordState
from atlas.domain.labels import TIME_STATUS
from atlas.domain.text import collapse_whitespace
from atlas.logging import get_logger
from atlas.pipeline.matching import Candidate
from atlas.pipeline.prompts import load_prompt
from atlas.pipeline.runner import StageContext
from atlas.pipeline.stages import StageError
from atlas.pipeline.statements import ROLE_LABELS, StatementDraft, add_usage
from atlas.providers.base import TextBlock, ToolCall
from atlas.review.changes import PROGRESS, ChangeAction, end_date, is_possible
from atlas.review.items import change_key

log = get_logger("atlas.pipeline.changes")

PROMPT = "changes"
PROMPT_VERSION = 1
# How much of the atlas one question shows.
MOST_CONCEPTS = 80
MOST_RELATIONSHIPS = 120
MAX_WHY_CHARS = 400
# What a change of these kinds says nothing without. An end may leave its date open.
NEEDS_VALUE = frozenset(ChangeAction) - {ChangeAction.END, ChangeAction.DELETE}

TOOL: dict[str, Any] = {
    "name": "propose_changes",
    "description": "Propose changes to what is already in the atlas, or none.",
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["changes"],
        "properties": {
            "changes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["action", "target", "to", "statements", "why"],
                    "properties": {
                        "action": {"type": "string", "enum": [a.value for a in ChangeAction]},
                        "target": {"type": "string", "description": "A handle: N3, or R2."},
                        "to": {"type": "string", "description": "As the action says, or empty."},
                        "statements": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Handles of the statements it rests on: T1, T4.",
                        },
                        "why": {"type": "string", "description": "One short sentence."},
                    },
                },
            }
        },
    },
}


@dataclass(frozen=True)
class Suggested:
    """What came of asking: the changes that could be made, and the call as it was."""

    changes: list[dict[str, Any]]
    # What the model returned, for the run's record. None when it was not asked, or declined.
    output: dict[str, Any] | None = None
    # How many of its changes could not be made, or were said twice.
    dropped: int = 0


def propose_changes(
    ctx: StageContext,
    statements: Mapping[str, StatementDraft],
    touched: Iterable[Candidate],
    usage: dict[str, int],
) -> Suggested:
    """The changes this source suggests to `touched`, the concepts near what was said,
    nearest first. `statements` is keyed by handle.

    With nothing said or nothing near it no model is asked. A model that declines leaves
    the source without suggestions; what was extracted from it is not lost with them.
    """
    concepts = {f"N{i}": node for i, node in enumerate(list(touched)[:MOST_CONCEPTS], start=1)}
    if not statements or not concepts:
        return Suggested([])
    edges = _between(ctx, concepts)
    chosen = ctx.models
    request = ToolCall(
        chosen.concepts,
        [TextBlock(load_prompt(PROMPT, PROMPT_VERSION))],
        [TextBlock(_render(ctx, statements, concepts, edges))],
        TOOL,
        purpose="changes",
        effort=chosen.concepts_effort,
        fallbacks=chosen.fallbacks,
        context={
            "concepts": {node.name: handle for handle, node in concepts.items()},
            "relationships": {edge.type: handle for handle, edge in edges.items()},
            "statements": {handle: s.text for handle, s in statements.items()},
        },
    )
    try:
        result = ctx.providers.extraction.call(request)
    except StageError as error:
        if error.retryable:
            raise
        log.warning("changes.not_asked", code=error.code, source_id=ctx.source.id)
        return Suggested([])
    add_usage(usage, result.usage)
    ids = {handle: node.id for handle, node in concepts.items()}
    ids |= {handle: str(edge.id) for handle, edge in edges.items()}
    returned = result.data.get("changes")
    items = returned if isinstance(returned, list) else []
    kept: dict[str, dict[str, Any]] = {}
    for item in items:
        change = _read(ctx, item, ids, statements)
        if change is None or change_key(change) in kept:
            continue
        if is_possible(ctx.session, change, ctx.run.id):
            kept[change_key(change)] = change
    return Suggested(list(kept.values()), result.data, len(items) - len(kept))


def _between(ctx: StageContext, concepts: Mapping[str, Candidate]) -> dict[str, Edge]:
    """The relationships among the concepts shown that have not ended, by handle."""
    ids = [node.id for node in concepts.values()]
    edges = ctx.session.scalars(
        select(Edge)
        .where(
            Edge.from_node_id.in_(ids),
            Edge.to_node_id.in_(ids),
            Edge.state == RecordState.ACTIVE.value,
            Edge.valid_to.is_(None),
        )
        .order_by(Edge.id)
        .limit(MOST_RELATIONSHIPS)
    )
    return {f"R{i}": edge for i, edge in enumerate(edges, start=1)}


def _render(
    ctx: StageContext,
    statements: Mapping[str, StatementDraft],
    concepts: Mapping[str, Candidate],
    edges: Mapping[str, Edge],
) -> str:
    lines = [f"Said on {ctx.source.occurred_at.date().isoformat()}:"]
    for handle, s in statements.items():
        about = f" (about: {s.about_time_text})" if s.about_time_text else ""
        lines.append(
            f'[{handle}] {ROLE_LABELS[s.speaker_role]}{about}: {s.text} | quote: "{s.quote}"'
        )
    lines += ["", "What the atlas already holds near this:"]
    for handle, node in concepts.items():
        standing = node.attributes.get(TIME_STATUS) or node.attributes.get(PROGRESS)
        marked = f" (marked {standing})" if standing else ""
        lines.append(
            f"[{handle}] {node.type}: {node.name}{marked}. {node.description or ''}".rstrip()
        )
    by_id = {node.id: handle for handle, node in concepts.items()}
    lines += ["", "Relationships between them:"]
    lines += [
        f"[{handle}] {by_id[str(e.from_node_id)]} {e.type} {by_id[str(e.to_node_id)]}"
        for handle, e in edges.items()
    ] or ["(none)"]
    lines += ["", "Propose the changes these statements call for, or none."]
    return "\n".join(lines)


def _read(
    ctx: StageContext,
    item: object,
    ids: Mapping[str, str],
    statements: Mapping[str, StatementDraft],
) -> dict[str, Any] | None:
    """One change as it is kept on the run, or None when it names nothing that was shown."""
    if not isinstance(item, dict):
        return None
    try:
        action = ChangeAction(str(item.get("action")))
    except ValueError:
        return None
    target = str(item.get("target", "")).strip("[] ")
    # A relationship can only end, and only a relationship can.
    if target not in ids or target.startswith("R") != (action is ChangeAction.END):
        return None
    cited = item.get("statements")
    handles = [str(s).strip("[] ") for s in cited] if isinstance(cited, list) else []
    said = [statements[handle].id for handle in dict.fromkeys(handles) if handle in statements]
    to = collapse_whitespace(str(item.get("to") or ""))
    if action is ChangeAction.MERGE:
        into = to.strip("[]")
        to = ids.get(into, "") if into.startswith("N") else ""
    elif action is ChangeAction.END:
        to = end_date(to, ctx.source.occurred_at)
    elif action is ChangeAction.DELETE:
        to = ""
    if not said or (action in NEEDS_VALUE and not to):
        return None
    return {
        "action": action.value,
        "target_id": ids[target],
        "to": to,
        "why": collapse_whitespace(str(item.get("why") or ""))[:MAX_WHY_CHARS],
        "statement_ids": said,
    }
