"""The owner's constellations: how the map is gathered, with the name and the note the
owner gave each (D-137).

Membership is worked out on every read from what is live, so a concept the owner
deleted is in no constellation at once (rule 19). Only the owner's own words are
stored: a name and a note, each change logged with what was there before (rule 20).
No job and no model writes here, and the companion path only reads (rule 12).
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.analysis import themes
from atlas.constellations.gather import HUB, THEME, Gathering, Mark, ThemeIn, gather
from atlas.db.models import Constellation as Row
from atlas.db.models import ConstellationEdit, MapLayout, MapPosition
from atlas.domain.generated.vocabulary import LifeArea
from atlas.graph.geometry import WEDGES
from atlas.graph.store import GraphNode, GraphStore

MAX_NAME_CHARS = 80
MAX_NOTE_CHARS = 2000
# A name and a note follow a constellation whose middle has moved while at least this
# share of the concepts they were written about is still in it.
KEEPS = 0.5
_IDS = uuid.UUID("5d0f2c1e-7a54-4c1b-9a37-2f1f6f0c9b1d")
AREAS = tuple(area.value for area in (*WEDGES, LifeArea.SELF))


class ConstellationError(Exception):
    """A request about a constellation that cannot be met. `code` is safe to log."""

    def __init__(self, code: str, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


@dataclass(frozen=True)
class Constellation:
    id: uuid.UUID
    anchor_kind: str
    anchor_id: uuid.UUID
    life_area: str
    # What it is called: by the owner, else by its theme, else by its middle.
    name: str
    # What it is called while themes are switched off: by the owner, else by its middle.
    plain_name: str
    owner_name: str | None
    note: str | None
    member_ids: tuple[uuid.UUID, ...]
    row_id: uuid.UUID | None = None

    @property
    def theme_id(self) -> uuid.UUID | None:
        return self.anchor_id if self.anchor_kind == THEME else None


def public_id(kind: str, anchor_id: uuid.UUID) -> uuid.UUID:
    """A theme's constellation carries the theme's id. One around a concept gets an id
    of its own, made from the concept's, so the two are never mistaken for each other."""
    return anchor_id if kind == THEME else uuid.uuid5(_IDS, str(anchor_id))


def home_of(node: GraphNode) -> str:
    return node.life_area or LifeArea.SELF.value


def on_map(session: Session, graph: GraphStore) -> list[GraphNode]:
    """The concepts the newest layout has placed. Nothing is made here: an owner who
    has never opened the map has no constellations yet."""
    layout = session.scalars(select(MapLayout).order_by(MapLayout.version.desc())).first()
    if layout is None:
        return []
    placed = set(
        session.scalars(
            select(MapPosition.node_id).where(
                MapPosition.layout_id == layout.id, MapPosition.area.is_(None)
            )
        )
    )
    return [node for node in graph.nodes() if node.id in placed]


def load(
    session: Session, graph: GraphStore, placed: Iterable[GraphNode] | None = None
) -> list[Constellation]:
    """Every constellation, with the owner's words on it. `placed` is the concepts on
    the map, when the caller has them already."""
    nodes = list(placed) if placed is not None else on_map(session, graph)
    ids = {node.id for node in nodes}
    found = gather(
        [
            Mark(node.id, node.name, home_of(node), node.evidence_count)
            for node in nodes
            if not node.is_self
        ],
        [
            (edge.from_id, edge.to_id)
            for edge in graph.edges()
            if edge.from_id in ids and edge.to_id in ids
        ],
        [
            ThemeIn(theme.id, theme.name, theme.life_area, members)
            for theme in themes.load(session, graph)
            if len(members := [i for i in theme.members if i in ids]) >= themes.MIN_MEMBERS
        ],
        AREAS,
    )
    rows = _match(found, list(session.scalars(select(Row).order_by(Row.created_at, Row.id))))
    return [_shown(one, rows.get((one.anchor_kind, one.anchor_id))) for one in found]


def _match(found: list[Gathering], rows: list[Row]) -> dict[tuple[str, uuid.UUID], Row]:
    """Which stored row belongs to which constellation: the one written on the same
    theme or middle, else the one most of whose concepts are still gathered here."""
    by_anchor = {(row.anchor_kind, row.anchor_id): row for row in rows}
    matched = {
        key: by_anchor[key]
        for one in found
        if (key := (one.anchor_kind, one.anchor_id)) in by_anchor
    }
    used = {row.id for row in matched.values()}
    candidates = []
    for one in found:
        key = (one.anchor_kind, one.anchor_id)
        if key in matched:
            continue
        members = set(one.member_ids)
        for row in rows:
            if row.id in used or row.life_area != one.life_area or not row.member_ids:
                continue
            share = len(members & set(row.member_ids)) / len(row.member_ids)
            if share >= KEEPS:
                candidates.append((-share, str(row.id), key, row))
    for _, _, key, row in sorted(candidates, key=lambda entry: entry[:2]):
        if key not in matched and row.id not in used:
            matched[key] = row
            used.add(row.id)
    return matched


def _shown(one: Gathering, row: Row | None) -> Constellation:
    owner_name = row.name if row else None
    return Constellation(
        id=public_id(one.anchor_kind, one.anchor_id),
        anchor_kind=one.anchor_kind,
        anchor_id=one.anchor_id,
        life_area=one.life_area,
        name=owner_name or one.theme_name or one.around,
        plain_name=owner_name or one.around,
        owner_name=owner_name,
        note=row.note if row else None,
        member_ids=one.member_ids,
        row_id=row.id if row else None,
    )


def _clean(text: str | None, limit: int, code: str) -> str | None:
    words = (text or "").strip()
    if len(words) > limit:
        raise ConstellationError(code, f"At most {limit} characters.")
    return words or None


def save(
    session: Session,
    graph: GraphStore,
    user_id: uuid.UUID,
    constellation_id: uuid.UUID,
    name: str | None,
    note: str | None,
) -> Constellation:
    """Keep the owner's name and note for one constellation. An empty one is taken
    away. Every change is logged with what was there before."""
    name = _clean(name, MAX_NAME_CHARS, "name_too_long")
    note = _clean(note, MAX_NOTE_CHARS, "note_too_long")
    one = next((c for c in load(session, graph) if c.id == constellation_id), None)
    if one is None:
        raise ConstellationError("constellation_not_found", "No such constellation.", 404)
    row = session.get(Row, one.row_id) if one.row_id else None
    before = {"name": row.name if row else None, "note": row.note if row else None}
    after = {"name": name, "note": note}
    if before == after:
        return one
    if row is None:
        row = Row(user_id=user_id, anchor_kind=one.anchor_kind, anchor_id=one.anchor_id)
        session.add(row)
    # The row follows the constellation as it is now, so it is found again next time.
    row.anchor_kind, row.anchor_id = one.anchor_kind, one.anchor_id
    row.life_area = one.life_area
    row.member_ids = list(one.member_ids)
    row.name, row.note = name, note
    row.updated_at = func.now()
    session.flush()
    session.add(
        ConstellationEdit(user_id=user_id, constellation_id=row.id, before=before, after=after)
    )
    session.flush()
    return next(c for c in load(session, graph) if c.id == constellation_id)


__all__ = ["HUB", "THEME", "Constellation", "ConstellationError", "load", "on_map", "save"]
