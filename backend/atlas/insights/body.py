"""What an insight is made of: paragraphs, each with what it cites.

Rules held here for every insight:

- Nothing is stored without citations: a paragraph that cites nothing is refused, and
  an insight with no paragraph is not stored at all.
- A paragraph is shown only while everything it cites is still there and live. One
  that rests on something the owner has since deleted is left out at once, whole,
  before any job has run again (rule 19).
"""

import datetime
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.analysis import derived
from atlas.db.models import HomeworkItem, Insight, Run, Statement
from atlas.graph.store import GraphStore

# What a paragraph may cite. A statement, a concept and a relationship are atlas items;
# a derived item is a pattern, a tension or a blind spot; homework is the owner's own.
STATEMENT, NODE, EDGE, DERIVED, HOMEWORK = "statement", "node", "edge", "derived", "homework"
KINDS = frozenset({STATEMENT, NODE, EDGE, DERIVED, HOMEWORK})


@dataclass(frozen=True)
class Ref:
    kind: str
    id: uuid.UUID


@dataclass(frozen=True)
class Paragraph:
    text: str
    cited: tuple[Ref, ...]
    # The part of the insight it belongs to, where the insight has parts.
    section: str | None = None
    # What kind of claim it is, when it is one nobody stated: `hypothesis` or `observed`.
    label: str | None = None


def to_json(paragraphs: Sequence[Paragraph]) -> dict[str, Any]:
    return {
        "paragraphs": [
            {
                "text": paragraph.text,
                "cited": [{"kind": ref.kind, "id": str(ref.id)} for ref in paragraph.cited],
                "section": paragraph.section,
                "label": paragraph.label,
            }
            for paragraph in paragraphs
        ]
    }


def from_json(body: dict[str, Any]) -> list[Paragraph]:
    return [
        Paragraph(
            text=str(item["text"]),
            cited=tuple(Ref(str(ref["kind"]), uuid.UUID(str(ref["id"]))) for ref in item["cited"]),
            section=item.get("section"),
            label=item.get("label"),
        )
        for item in body.get("paragraphs", [])
    ]


def all_cited(paragraphs: Iterable[Paragraph]) -> list[Ref]:
    """Every reference of every paragraph, once each, in order."""
    return list(dict.fromkeys(ref for paragraph in paragraphs for ref in paragraph.cited))


def store(
    session: Session,
    user_id: uuid.UUID,
    run: Run,
    kind: str,
    paragraphs: Sequence[Paragraph],
    *,
    source_id: uuid.UUID | None = None,
    period_from: datetime.datetime | None = None,
    period_to: datetime.datetime | None = None,
) -> Insight | None:
    """Store one insight under `run`. Returns None, and stores nothing, when there is
    no paragraph to store."""
    for paragraph in paragraphs:
        if not paragraph.text.strip():
            raise ValueError("an insight paragraph needs words")
        if not paragraph.cited:
            raise ValueError("an insight paragraph must cite what it rests on")
        if any(ref.kind not in KINDS for ref in paragraph.cited):
            raise ValueError("an insight paragraph cites a kind of thing there is not")
    if not paragraphs:
        return None
    insight = Insight(
        user_id=user_id,
        kind=kind,
        period_from=period_from,
        period_to=period_to,
        body=to_json(paragraphs),
        cited=[{"kind": ref.kind, "id": str(ref.id)} for ref in all_cited(paragraphs)],
        run_id=run.id,
        source_id=source_id,
    )
    session.add(insight)
    session.flush()
    return insight


def live(session: Session, graph: GraphStore, refs: Iterable[Ref]) -> set[Ref]:
    """The references that still point at something live. Each kind is read the way
    every other reader reads it: through the live-rows filter or the graph."""
    wanted: dict[str, set[uuid.UUID]] = {}
    for ref in refs:
        wanted.setdefault(ref.kind, set()).add(ref.id)
    found: set[Ref] = set()
    if STATEMENT in wanted:
        found |= {
            Ref(STATEMENT, statement_id)
            for statement_id in session.scalars(
                select(Statement.id).where(Statement.id.in_(wanted[STATEMENT]))
            )
        }
    found |= {Ref(NODE, i) for i in wanted.get(NODE, ()) if graph.node(i) is not None}
    found |= {Ref(EDGE, i) for i in wanted.get(EDGE, ()) if graph.edge(i) is not None}
    if DERIVED in wanted:
        holding = {item.id for item in derived.load(session, graph)}
        found |= {Ref(DERIVED, i) for i in wanted[DERIVED] if i in holding}
    if HOMEWORK in wanted:
        found |= {
            Ref(HOMEWORK, item_id)
            for item_id in session.scalars(
                select(HomeworkItem.id).where(HomeworkItem.id.in_(wanted[HOMEWORK]))
            )
        }
    return found


def visible(session: Session, graph: GraphStore, insight: Insight) -> tuple[list[Paragraph], int]:
    """The paragraphs of an insight that may be shown, and how many are held back
    because something they rest on is no longer there."""
    paragraphs = from_json(insight.body)
    there = live(session, graph, all_cited(paragraphs))
    shown = [p for p in paragraphs if all(ref in there for ref in p.cited)]
    return shown, len(paragraphs) - len(shown)
