"""Which chapters each concept and relationship is in, read from the live atlas (D-121).

The rules are in `atlas.domain.chapters`. This reads what they need: the owner's
settings, what the owner said about a concept, and the times the statements behind it
are about. Only live rows are read, through the shared filter. A phrase of time is
content: it is read here and never logged.
"""

import datetime
import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from atlas.db.models import Evidence, Node, Statement, UserSettings
from atlas.domain.chapters import (
    CHAPTERS,
    Chapter,
    ChapterSettings,
    attribute_period,
    carries_on,
    in_order,
    in_words,
    lasting,
    of_link,
    period,
)
from atlas.domain.generated.vocabulary import EvidenceStance
from atlas.graph.store import GraphEdge, GraphStore

# What placed a concept in its chapters: the owner, or what was said about its time.
# `none`: it has no time yet.
PlacedBy = Literal["owner", "said", "none"]


@dataclass(frozen=True)
class Placing:
    chapters: list[Chapter]
    by: PlacedBy

    @property
    def known(self) -> list[Chapter] | None:
        return self.chapters if self.by != "none" else None


NOWHERE = Placing([], "none")


def chapter_settings(session: Session) -> ChapterSettings:
    row = session.scalar(select(UserSettings))
    if row is None:
        return ChapterSettings()
    return ChapterSettings(row.birth_year, row.adolescence_from, row.adulthood_from)


def set_chapter_settings(
    session: Session, user_id: uuid.UUID, wanted: ChapterSettings
) -> ChapterSettings:
    row = session.scalar(select(UserSettings))
    if row is None:
        row = UserSettings(user_id=user_id, review_modes={})
        session.add(row)
    row.birth_year = wanted.birth_year
    row.adolescence_from = wanted.adolescence_from
    row.adulthood_from = wanted.adulthood_from
    row.updated_at = func.now()
    session.flush()
    return chapter_settings(session)


@dataclass(frozen=True)
class Told:
    """The time one statement is about, as it was given: days, or a phrase, or both."""

    start: datetime.date | None = None
    end: datetime.date | None = None
    words: str | None = None

    def chapters(self, settings: ChapterSettings) -> list[Chapter]:
        """Days say it best. The words are read when no day places it, or when they say that
        what began on a day has gone on since."""
        goes_on = self.start is not None and self.end is None and carries_on(self.words)
        days = (lasting if goes_on else period)(self.start, self.end)
        placed = settings.of_periods([days]) if days else []
        return placed or in_words(self.words, settings)


def told_times(
    session: Session, target_ids: set[uuid.UUID] | None = None
) -> dict[uuid.UUID, list[Told]]:
    """The times the statements behind each concept and relationship are about. A
    statement that disputes a thing does not place it: "never as a child" is not a
    childhood memory."""
    query = (
        select(
            Evidence.target_id, Statement.about_from, Statement.about_to, Statement.about_time_text
        )
        .join(Statement, Statement.id == Evidence.statement_id)
        .where(
            Evidence.stance == EvidenceStance.SUPPORTS.value,
            or_(
                Statement.about_from.is_not(None),
                Statement.about_to.is_not(None),
                Statement.about_time_text.is_not(None),
            ),
        )
    )
    if target_ids is not None:
        query = query.where(Evidence.target_id.in_(target_ids))
    found: dict[uuid.UUID, list[Told]] = defaultdict(list)
    for target_id, start, end, words in session.execute(query):
        found[target_id].append(Told(start, end, words))
    return found


class Placeable(Protocol):
    """What of a concept decides its chapters: a row, or a node of the graph."""

    @property
    def type(self) -> str: ...
    @property
    def attributes(self) -> dict[str, Any]: ...
    @property
    def chapters(self) -> Sequence[str]: ...


def place(node: Placeable, told: list[Told], settings: ChapterSettings) -> Placing:
    """One concept. The owner's own concept is in every chapter: it is their life."""
    if node.attributes.get("is_self"):
        return Placing(list(CHAPTERS), "owner")
    if node.chapters:
        return Placing(in_order(Chapter(c) for c in node.chapters), "owner")
    found = {chapter for time in told for chapter in time.chapters(settings)}
    own = attribute_period(node.type, node.attributes)
    if own is not None:
        found |= settings.spanned(own)
    return Placing(in_order(found), "said") if found else NOWHERE


def placed(session: Session, node: Node) -> Placing:
    """One concept as it stands in the database now."""
    session.flush()
    told = told_times(session, {node.id}).get(node.id, [])
    return place(node, told, chapter_settings(session))


def place_edge(
    edge: GraphEdge,
    told: list[Told],
    ends: tuple[Placing, Placing],
    settings: ChapterSettings,
) -> list[Chapter]:
    found = {chapter for time in told for chapter in time.chapters(settings)}
    valid = lasting(edge.valid_from, edge.valid_to)
    if valid is not None:
        found |= settings.spanned(valid)
    return of_link(ends[0].known, ends[1].known, in_order(found))


@dataclass(frozen=True)
class ChapterMap:
    """Every concept and relationship of one atlas, placed."""

    settings: ChapterSettings
    nodes: dict[uuid.UUID, Placing]
    edges: dict[uuid.UUID, list[Chapter]]

    def node(self, node_id: uuid.UUID) -> Placing:
        return self.nodes.get(node_id, NOWHERE)

    def edge(self, edge_id: uuid.UUID) -> list[Chapter]:
        return self.edges.get(edge_id, [])

    def crosses(self, edge: GraphEdge) -> bool:
        """The two ends have their times and share none."""
        one, other = self.node(edge.from_id), self.node(edge.to_id)
        return bool(one.chapters and other.chapters) and not set(one.chapters) & set(other.chapters)


def load_chapters(session: Session, graph: GraphStore) -> ChapterMap:
    settings = chapter_settings(session)
    told = told_times(session)
    nodes = {node.id: place(node, told.get(node.id, []), settings) for node in graph.nodes()}
    edges = {
        edge.id: place_edge(
            edge,
            told.get(edge.id, []),
            (nodes.get(edge.from_id, NOWHERE), nodes.get(edge.to_id, NOWHERE)),
            settings,
        )
        for edge in graph.edges()
    }
    return ChapterMap(settings, nodes, edges)


def this_year() -> int:
    return datetime.datetime.now(datetime.UTC).year
