"""The layout stage: give every new concept a position on the map and save it.

Layout runs in the worker, so every device shows the same map.
"""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from atlas.analysis import runner as analysis
from atlas.companion import brief, curiosity
from atlas.db.models import Evidence, MapLayout, MapPosition, Statement
from atlas.domain.generated.vocabulary import LifeArea, NodeType
from atlas.graph.geometry import Geometry
from atlas.graph.layout import ToPlace, band_for, place, trade_places
from atlas.graph.store import GraphNode, load_graph
from atlas.insights import runner as insights
from atlas.pipeline import memory
from atlas.pipeline.runner import StageContext
from atlas.pipeline.stages import Next, Outcome

# Version 2: wider margins, and three bands by how many sources a concept appears in.
# A user's first placement after the version rises places every landmark again, once.
LAYOUT_VERSION = 2


def layout_seed(user_id: uuid.UUID) -> int:
    """Fixed per user, so a user's borders never change."""
    return user_id.int % (2**31)


def current_layout(session: Session, user_id: uuid.UUID) -> tuple[MapLayout, Geometry]:
    """The user's newest layout, created as version 1 the first time it is needed."""
    layout = session.scalars(select(MapLayout).order_by(MapLayout.version.desc())).first()
    if layout is None:
        geometry = Geometry(layout_seed(user_id))
        layout = MapLayout(
            user_id=user_id, version=LAYOUT_VERSION, parameters=geometry.parameters()
        )
        session.add(layout)
        session.flush()
        return layout, geometry
    return layout, Geometry(int(layout.parameters["seed"]))


def layout_for_placing(session: Session, user_id: uuid.UUID) -> tuple[MapLayout, Geometry]:
    """The layout to place into. An older one is followed by a new, empty one with the same
    borders, so everything is placed again under the current rules."""
    layout, geometry = current_layout(session, user_id)
    if layout.version < LAYOUT_VERSION:
        layout = MapLayout(
            user_id=user_id, version=LAYOUT_VERSION, parameters=geometry.parameters()
        )
        session.add(layout)
        session.flush()
    return layout, geometry


def sources_by_node(session: Session) -> dict[uuid.UUID, set[uuid.UUID]]:
    """The sources each concept has live evidence in."""
    sources: dict[uuid.UUID, set[uuid.UUID]] = {}
    for node_id, source_id in session.execute(
        select(Evidence.target_id, Statement.source_id)
        .join(Statement, Statement.id == Evidence.statement_id)
        .where(Evidence.target_kind == "node")
        .distinct()
    ):
        sources.setdefault(node_id, set()).add(source_id)
    return sources


def home_of(node: GraphNode) -> LifeArea:
    return LifeArea(node.life_area) if node.life_area else LifeArea.SELF


ECHO_MARK = "@"


def echo_id(node_id: uuid.UUID, area: str) -> str:
    return f"{node_id}{ECHO_MARK}{area}"


def echo_areas(node: GraphNode) -> list[str]:
    """The other life areas the owner put this concept in, where an echo of it is drawn."""
    if node.is_self:
        return []
    return sorted(area for area in node.also_in if area != home_of(node).value)


def row_id(row: MapPosition) -> str:
    return echo_id(row.node_id, row.area) if row.area else str(row.node_id)


def place_new_concepts(session: Session, user_id: uuid.UUID) -> int:
    """Place every active concept that has no position. Returns how many were placed."""
    layout, geometry = layout_for_placing(session, user_id)
    graph = load_graph(session)
    on_map = {node.id: node for node in graph.nodes() if node.type != NodeType.UNSORTED.value}
    seen_in = sources_by_node(session)
    bands = {
        node.id: None if node.is_self else band_for(len(seen_in.get(node.id, ())))
        for node in on_map.values()
    }
    rows = session.scalars(select(MapPosition).where(MapPosition.layout_id == layout.id)).all()

    # A concept that moved to another band first tries to exchange places with one that
    # spilled into that band (D-088). What cannot trade is placed again below.
    kept = {
        row_id(row): row
        for row in rows
        if (node := on_map.get(row.node_id)) is not None
        and (row.area is None or row.area in echo_areas(node))
    }
    homes = {
        key: LifeArea(row.area) if row.area else home_of(on_map[row.node_id])
        for key, row in kept.items()
    }
    traded = trade_places(
        geometry,
        {key: (row.x, row.y) for key, row in kept.items()},
        homes,
        {key: bands[row.node_id] for key, row in kept.items()},
        [key for key, row in kept.items() if row.band != bands[row.node_id]],
    )
    for key, (x, y) in traded.items():
        kept[key].x, kept[key].y = x, y
        kept[key].band = bands[kept[key].node_id]

    existing: dict[str, tuple[float, float]] = {}
    for row in rows:
        node = on_map.get(row.node_id)
        # A landmark is placed again when its concept moves to another band.
        changed_band = node is not None and row.band != bands[node.id]
        if row.area is not None:
            # An echo goes when the owner no longer has the concept in that area.
            if node is None or changed_band or row.area not in echo_areas(node):
                session.execute(delete(MapPosition).where(MapPosition.id == row.id))
            else:
                existing[echo_id(row.node_id, row.area)] = (row.x, row.y)
            continue
        # A position goes when its concept leaves the map, or when its home area changes.
        moved_home = (
            node is not None
            and not node.is_self
            and geometry.region_of((row.x, row.y)) is not home_of(node)
        )
        if node is None or moved_home or changed_band:
            session.execute(delete(MapPosition).where(MapPosition.id == row.id))
        else:
            existing[str(row.node_id)] = (row.x, row.y)

    new = [
        ToPlace(
            id=str(node.id),
            key=f"{node.type}:{node.normalized_name}",
            home=home_of(node),
            weights=node.life_area_weights,
            neighbours=[str(n.node.id) for n in graph.neighbours(node.id)],
            is_self=node.is_self,
            band=bands[node.id],
        )
        for node in on_map.values()
        if str(node.id) not in existing
    ]
    # An echo sits in its own area by that area alone: no weights, no neighbours.
    new += [
        ToPlace(
            id=echo_id(node.id, area),
            key=f"{node.type}:{node.normalized_name}@{area}",
            home=LifeArea(area),
            band=bands[node.id],
        )
        for node in on_map.values()
        for area in echo_areas(node)
        if echo_id(node.id, area) not in existing
    ]
    for placed_id, (x, y) in place(geometry, existing, new).items():
        node_id, _, area = placed_id.partition(ECHO_MARK)
        session.add(
            MapPosition(
                user_id=user_id,
                node_id=uuid.UUID(node_id),
                layout_id=layout.id,
                x=x,
                y=y,
                area=area or None,
                band=bands[uuid.UUID(node_id)],
            )
        )
    session.flush()
    return len(new)


def place_stage(ctx: StageContext) -> Outcome:
    placed = place_new_concepts(ctx.session, ctx.user_id)
    # The atlas has changed: what Ljós noted is tied to what was committed, and the
    # standing page he is given is written again (M11).
    linked = memory.link_notes(ctx.session, ctx.source.id)
    brief.rebuild(ctx.session, ctx.user_id, ctx.run.id)
    # ... and what he may be curious about is worked out again (M15).
    candidates = curiosity.plan(ctx.session, ctx.user_id, ctx.run.id)
    # ... and the analysis jobs that rest on the atlas are queued (M17).
    analysis.enqueue(ctx.session, ctx.user_id, ctx.settings)
    # ... and a therapy session's summary is asked for (M20).
    insights.enqueue_summary(ctx.session, ctx.user_id, ctx.source, ctx.settings)
    # ... and what it gives the owner's homework list is proposed (M20).
    insights.enqueue_proposals(ctx.session, ctx.user_id, ctx.source, ctx.settings)
    # ... and what is worth asking the owner about it (D-148).
    insights.enqueue_questions(ctx.session, ctx.user_id, ctx.source, ctx.settings)
    return Next(None, usage={"placed": placed, "notes_linked": linked, "candidates": candidates})
