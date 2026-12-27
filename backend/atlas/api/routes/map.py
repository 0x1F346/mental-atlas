"""Read API for the map: the map document, one concept, and the quotes behind it."""

import datetime
import re
import textwrap
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.analysis import derived, themes
from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.companion.conversations import companion_state
from atlas.constellations import store as constellations
from atlas.db.models import (
    Evidence,
    MapPosition,
    MediaFile,
    Node,
    NodeAlias,
    Segment,
    Source,
    Statement,
)
from atlas.db.seed import LIFE_AREA_NAMES
from atlas.domain import rules
from atlas.domain.chapters import Chapter, ChapterSettings
from atlas.domain.generated.vocabulary import (
    EvidenceBasis,
    EvidenceStance,
    LifeArea,
    NodeType,
    NoticedBy,
    RecordState,
    RelationshipType,
    SourceKind,
    SpeakerRole,
    StatementKind,
    Status,
)
from atlas.domain.labels import Over, labels_of, over_as
from atlas.domain.people import is_pronoun, real_names
from atlas.graph.chapters import ChapterMap, PlacedBy, Told, chapter_settings, load_chapters
from atlas.graph.geometry import SIZE, WEDGES
from atlas.graph.light import region_light
from atlas.graph.store import MAX_HOPS, GraphEdge, GraphNode, GraphStore, load_graph
from atlas.graph.territory import outline
from atlas.pipeline.place import current_layout, sources_by_node

router = APIRouter(tags=["map"])


def graph_store(db: DbDep) -> GraphStore:
    return load_graph(db)


GraphDep = Annotated[GraphStore, Depends(graph_store)]


class Region(BaseModel):
    key: LifeArea
    name: str
    # Points are [x, y] pairs in map units.
    anchor: list[float]
    polygon: list[list[float]]
    # 0 (nothing known here) to 1, from the number of quotes behind what is drawn here.
    # Never from dates or visits, and never from what the quotes say.
    light: float = 0.0


class Echo(BaseModel):
    """A second place the same concept is drawn, in another life area the owner chose."""

    area: LifeArea
    x: float
    y: float


class Landmark(BaseModel):
    id: uuid.UUID
    type: NodeType
    kind: str | None
    name: str
    x: float
    y: float
    life_area: LifeArea
    status: Status
    # Plain-language label. A hypothesis always carries one (the hypothesis rule).
    status_line: str
    is_hypothesis: bool
    noticed_by: list[NoticedBy]
    evidence_count: int
    first_seen_at: datetime.datetime | None
    last_seen_at: datetime.datetime | None
    is_self: bool
    source_ids: list[uuid.UUID]
    # The first sentence of its description, for the box that names what is pointed at.
    about: str | None = None
    labels: dict[str, str] = {}
    over: Over | None = None
    echoes: list[Echo] = []
    # The chapters of the owner's life it is in, and what says so. None: no time yet.
    chapters: list[Chapter] = []
    placed_by: PlacedBy = "none"


class Link(BaseModel):
    """A relationship between two landmarks. The map draws it without its quotes."""

    id: uuid.UUID
    type: RelationshipType
    from_id: uuid.UUID
    to_id: uuid.UUID
    is_hypothesis: bool
    evidence_count: int
    chapters: list[Chapter] = []
    # Its two ends have their times and share no chapter.
    crosses: bool = False


class Territory(BaseModel):
    """A theme, drawn as a shaded area around its members. A grouping nobody stated:
    it carries its label wherever it is shown."""

    id: uuid.UUID
    name: str
    life_area: LifeArea
    # A place in the palette, kept for as long as the theme lives.
    colour: int
    status: Status
    status_line: str
    is_hypothesis: bool
    member_ids: list[uuid.UUID]
    polygon: list[list[float]]
    # Where its name is written: above the shape, in the middle.
    anchor: list[float]


class ConstellationOut(BaseModel):
    """One constellation: the concepts the map draws together, and what the owner calls
    it. A way the map is gathered, not something anybody said."""

    id: uuid.UUID
    life_area: LifeArea
    # What it is called: by the owner, else by its theme, else by the concept in its middle.
    name: str
    # What it is called while themes are switched off.
    plain_name: str
    # The owner's own name and note for it, when they gave one.
    owner_name: str | None = None
    note: str | None = None
    # The most mentioned first.
    member_ids: list[uuid.UUID]
    # The theme it draws. None when it is a concept and what it is connected to.
    theme_id: uuid.UUID | None = None


class ConstellationIn(BaseModel):
    # Empty takes the owner's name or note away.
    name: str | None = Field(default=None, max_length=constellations.MAX_NAME_CHARS)
    note: str | None = Field(default=None, max_length=constellations.MAX_NOTE_CHARS)


class Route(BaseModel):
    """A pattern, drawn as a line through its steps in order. It may cross borders."""

    id: uuid.UUID
    name: str
    status: Status
    status_line: str
    is_hypothesis: bool
    # Landmarks, first step first.
    step_ids: list[uuid.UUID]
    # How many events it was seen in.
    event_count: int


class Marker(BaseModel):
    """A tension or a blind spot, marked where the concepts it rests on are drawn."""

    id: uuid.UUID
    kind: Literal["tension", "blind_spot"]
    name: str
    status: Status
    status_line: str
    is_hypothesis: bool
    # The sides of a tension, or the one concept a blind spot concerns.
    node_ids: list[uuid.UUID]
    x: float
    y: float


class ChaptersOut(BaseModel):
    """When the chapters of the owner's life were. Without a birth year no date is placed."""

    birth_year: int | None
    adolescence_from: int
    adulthood_from: int


def chapters_out(settings: ChapterSettings) -> ChaptersOut:
    return ChaptersOut(
        birth_year=settings.birth_year,
        adolescence_from=settings.adolescence_from,
        adulthood_from=settings.adulthood_from,
    )


class MapDocument(BaseModel):
    layout_version: int
    size: float
    regions: list[Region]
    landmarks: list[Landmark]
    territories: list[Territory] = []
    constellations: list[ConstellationOut] = []
    routes: list[Route] = []
    markers: list[Marker] = []
    links: list[Link] = []
    chapters: ChaptersOut
    # How many items wait in the unsorted tray. They are kept off the map.
    unsorted_count: int = 0


class NodeSummary(BaseModel):
    id: uuid.UUID
    type: NodeType
    kind: str | None
    name: str
    status: Status
    status_line: str
    is_hypothesis: bool
    # Labels the owner set, and an event's past or tentative from its `occurrence`.
    labels: dict[str, str] = {}
    # How it came to be over, when it is. The atlas draws such a rune faint (D-145).
    over: Over | None = None


class RelationshipOut(BaseModel):
    edge_id: uuid.UUID
    type: RelationshipType
    direction: Literal["out", "in"]
    status: Status
    status_line: str
    is_hypothesis: bool
    evidence_count: int
    valid_from: datetime.date | None
    valid_to: datetime.date | None
    other: NodeSummary
    chapters: list[Chapter] = []
    # Its two ends have their times and share no chapter. `other_chapters` says where to go.
    crosses: bool = False
    other_chapters: list[Chapter] = []


class ConnectionEdge(BaseModel):
    edge_id: uuid.UUID
    type: RelationshipType
    from_id: uuid.UUID
    to_id: uuid.UUID
    status: Status
    is_hypothesis: bool
    evidence_count: int


class ConnectionsOut(BaseModel):
    """What connects two concepts: the concepts in between and the relationships used."""

    first: NodeSummary
    second: NodeSummary
    # Concepts on a path between the two, nearest to `first` first.
    between: list[NodeSummary]
    edges: list[ConnectionEdge]
    # The two are related directly, whatever else connects them.
    direct: bool
    max_hops: int
    truncated: bool


class SearchHit(NodeSummary):
    # Where the words were found: the name, another name, or the description.
    matched: Literal["name", "alias", "description"]
    # The other name that matched, when `matched` is "alias".
    alias: str | None = None


SEARCH_LIMIT = 50
_RANK = {"name": 0, "alias": 1, "description": 2}


class NodeDetail(NodeSummary):
    # Who a person is to the owner, as a note under their name.
    who: str | None = None
    description: str | None
    attributes: dict[str, object]
    aliases: list[str]
    life_area: LifeArea
    # Other life areas the owner put this in.
    also_in: list[LifeArea] = []
    noticed_by: list[NoticedBy]
    evidence_count: int
    first_seen_at: datetime.datetime | None
    last_seen_at: datetime.datetime | None
    is_self: bool
    chapters: list[Chapter] = []
    placed_by: PlacedBy = "none"
    relationships: list[RelationshipOut]


class EvidenceItem(BaseModel):
    id: uuid.UUID
    stance: EvidenceStance
    basis: EvidenceBasis
    statement_id: uuid.UUID
    quote: str
    text: str
    kind: StatementKind
    speaker_role: SpeakerRole
    said_at: datetime.datetime
    start_ms: int | None
    end_ms: int | None
    segment_id: uuid.UUID
    source_id: uuid.UUID
    source_title: str
    source_kind: SourceKind
    source_occurred_at: datetime.datetime
    # The derived audio to play from start_ms; null for written sources.
    audio_media_id: uuid.UUID | None
    # The time it is about, when it says, and the chapters that falls in.
    about_from: datetime.date | None = None
    about_to: datetime.date | None = None
    about_time_text: str | None = None
    chapters: list[Chapter] = []


class EvidenceOut(BaseModel):
    target_kind: Literal["node", "edge"]
    target_id: uuid.UUID
    title: str
    status: Status
    status_line: str
    is_hypothesis: bool
    items: list[EvidenceItem]


def _home(node: GraphNode) -> LifeArea:
    return LifeArea(node.life_area) if node.life_area else LifeArea.SELF


# A first sentence shorter than this is more likely "Dr." than a sentence.
_FIRST_SENTENCE = re.compile(r"^.{25,}?[.!?](?=\s|$)")
BRIEF_CHARS = 140


def in_brief(description: str | None) -> str | None:
    """The first sentence of a description, cut at a word when it is a long one."""
    text = " ".join((description or "").split())
    if not text:
        return None
    first = _FIRST_SENTENCE.match(text)
    return textwrap.shorten(first[0] if first else text, BRIEF_CHARS, placeholder="…")


def summary_of(node: GraphNode) -> NodeSummary:
    status = Status(node.status)
    return NodeSummary(
        id=node.id,
        type=NodeType(node.type),
        kind=node.kind,
        name=node.name,
        status=status,
        status_line=rules.status_line(status),
        is_hypothesis=status is Status.HYPOTHESIS,
        labels=labels_of(node.type, node.attributes),
        over=over_as(node.attributes),
    )


@router.get("/map")
def get_map(auth: AuthDep, db: DbDep, graph: GraphDep) -> MapDocument:
    """Regions as polygons and landmarks as points. Unsorted items are kept off the map."""
    layout, _ = current_layout(db, auth.user_id)
    shapes = layout.parameters["regions"]
    # The greeting's "new since you last looked" is counted from here. Never shown.
    companion_state(db, auth.user_id).map_seen_at = db.scalar(select(func.now()))
    positions: dict[uuid.UUID, tuple[float, float]] = {}
    echoes: dict[uuid.UUID, list[Echo]] = {}
    for row in db.scalars(
        select(MapPosition)
        .where(MapPosition.layout_id == layout.id)
        .order_by(MapPosition.area.nulls_first())
    ):
        if row.area is None:
            positions[row.node_id] = (row.x, row.y)
        else:
            echoes.setdefault(row.node_id, []).append(
                Echo(area=LifeArea(row.area), x=row.x, y=row.y)
            )
    sources = sources_by_node(db)
    chapters = load_chapters(db, graph)
    landmarks = []
    placed = []
    quotes: dict[LifeArea, int] = {}
    for node in graph.nodes():
        if node.id not in positions:
            continue
        placed.append(node)
        summary = summary_of(node)
        if not summary.is_hypothesis:
            drawn_in = {_home(node), *(echo.area for echo in echoes.get(node.id, []))}
            for area in drawn_in:
                quotes[area] = quotes.get(area, 0) + node.evidence_count
        landmarks.append(
            Landmark(
                **summary.model_dump(),
                x=positions[node.id][0],
                y=positions[node.id][1],
                life_area=_home(node),
                noticed_by=[NoticedBy(n) for n in node.noticed_by],
                evidence_count=node.evidence_count,
                first_seen_at=node.first_seen_at,
                last_seen_at=node.last_seen_at,
                is_self=node.is_self,
                source_ids=sorted(sources.get(node.id, set())),
                about=node.who or in_brief(node.description),
                echoes=echoes.get(node.id, []),
                chapters=chapters.node(node.id).chapters,
                placed_by=chapters.node(node.id).by,
            )
        )
    regions = [
        Region(
            key=area,
            name=LIFE_AREA_NAMES[area],
            anchor=shapes[area.value]["anchor"],
            polygon=shapes[area.value]["polygon"],
            light=region_light(quotes.get(area, 0)),
        )
        for area in (*WEDGES, LifeArea.SELF)
    ]
    return MapDocument(
        layout_version=layout.version,
        size=SIZE,
        regions=regions,
        landmarks=landmarks,
        territories=_territories(db, graph, positions),
        constellations=[_constellation(one) for one in constellations.load(db, graph, placed)],
        routes=_routes(db, graph, positions),
        markers=_markers(db, graph, positions),
        links=_links(graph, {mark.id for mark in landmarks}, chapters),
        chapters=chapters_out(chapters.settings),
        unsorted_count=db.scalar(
            select(func.count())
            .select_from(Node)
            .where(Node.type == NodeType.UNSORTED.value, Node.state == RecordState.ACTIVE.value)
        )
        or 0,
    )


def _links(graph: GraphStore, on_map: set[uuid.UUID], chapters: ChapterMap) -> list[Link]:
    return [
        Link(
            id=edge.id,
            type=RelationshipType(edge.type),
            from_id=edge.from_id,
            to_id=edge.to_id,
            is_hypothesis=Status(edge.status) is Status.HYPOTHESIS,
            evidence_count=edge.evidence_count,
            chapters=chapters.edge(edge.id),
            crosses=chapters.crosses(edge),
        )
        for edge in graph.edges()
        if edge.from_id in on_map and edge.to_id in on_map
    ]


def _markers(
    db: Session, graph: GraphStore, positions: dict[uuid.UUID, tuple[float, float]]
) -> list[Marker]:
    """Tensions and blind spots whose every concept is on the map. A tension between
    two concepts sits halfway between them; the rest sit at their one concept."""
    found = []
    for kind, link in (
        (NodeType.TENSION, RelationshipType.BETWEEN),
        (NodeType.BLIND_SPOT, RelationshipType.CONCERNS),
    ):
        for item in derived.load(db, graph, kind.value):
            cited = item.cited(link.value)
            if not cited or any(node_id not in positions for node_id in cited):
                continue
            points = [positions[node_id] for node_id in cited]
            status = Status(item.status)
            found.append(
                Marker(
                    id=item.id,
                    kind=kind.value,
                    name=item.name,
                    status=status,
                    status_line=rules.status_line(status),
                    is_hypothesis=status is Status.HYPOTHESIS,
                    node_ids=cited,
                    x=round(sum(x for x, _ in points) / len(points), 2),
                    y=round(sum(y for _, y in points) / len(points), 2),
                )
            )
    return found


def _territories(
    db: Session, graph: GraphStore, positions: dict[uuid.UUID, tuple[float, float]]
) -> list[Territory]:
    """Themes as shapes around their members' home positions."""
    found = []
    for theme in themes.load(db, graph):
        members = [node_id for node_id in theme.members if node_id in positions]
        if len(members) < themes.MIN_MEMBERS:
            continue
        shape = outline([positions[node_id] for node_id in members])
        status = Status(theme.status)
        found.append(
            Territory(
                id=theme.id,
                name=theme.name,
                life_area=LifeArea(theme.life_area),
                colour=theme.colour,
                status=status,
                status_line=rules.status_line(status),
                is_hypothesis=status is Status.HYPOTHESIS,
                member_ids=members,
                polygon=[[x, y] for x, y in shape],
                anchor=[
                    round(sum(x for x, _ in shape) / len(shape), 1),
                    min(y for _, y in shape),
                ],
            )
        )
    return found


def _constellation(one: constellations.Constellation) -> ConstellationOut:
    return ConstellationOut(
        id=one.id,
        life_area=LifeArea(one.life_area),
        name=one.name,
        plain_name=one.plain_name,
        owner_name=one.owner_name,
        note=one.note,
        member_ids=list(one.member_ids),
        theme_id=one.theme_id,
    )


@router.put("/map/constellations/{constellation_id}")
def name_constellation(
    constellation_id: uuid.UUID, body: ConstellationIn, auth: AuthDep, db: DbDep, graph: GraphDep
) -> ConstellationOut:
    """The owner's own name and note for a constellation. Which concepts are in it does
    not change, and nothing else in the atlas does."""
    try:
        saved = constellations.save(db, graph, auth.user_id, constellation_id, body.name, body.note)
    except constellations.ConstellationError as error:
        raise ApiError(error.status, error.code, error.message) from error
    return _constellation(saved)


def _routes(
    db: Session, graph: GraphStore, positions: dict[uuid.UUID, tuple[float, float]]
) -> list[Route]:
    """Patterns whose every step is on the map."""
    found = []
    for item in derived.load(db, graph, NodeType.PATTERN.value):
        steps = item.cited(RelationshipType.HAS_STEP.value)
        if len(steps) < 2 or any(step not in positions for step in steps):
            continue
        status = Status(item.status)
        found.append(
            Route(
                id=item.id,
                name=item.name,
                status=status,
                status_line=rules.status_line(status),
                is_hypothesis=status is Status.HYPOTHESIS,
                step_ids=steps,
                event_count=len(item.cited(RelationshipType.SEEN_IN.value)),
            )
        )
    return found


class SearchIn(BaseModel):
    q: str = Field(max_length=200)


@router.post("/search")
def search(body: SearchIn, db: DbDep, graph: GraphDep) -> list[SearchHit]:
    """Find concepts on the map by their name, other names or description.

    Every word asked for must appear in the same field. Plain text matching over the
    graph already in memory: no model or embedding call is made.

    The words travel in the request's body, not its address: an address is printed by
    the server's access log and kept by whatever stands in front of it (rule 9).
    """
    words = body.q.casefold().split()
    if not words:
        return []
    on_map = {node.id: node for node in graph.nodes() if node.type != NodeType.UNSORTED.value}
    aliases: dict[uuid.UUID, list[str]] = {}
    for node_id, alias in db.execute(select(NodeAlias.node_id, NodeAlias.alias)):
        if node_id in on_map and not is_pronoun(alias):
            aliases.setdefault(node_id, []).append(alias)

    def has(text: str | None) -> bool:
        folded = (text or "").casefold()
        return all(word in folded for word in words)

    hits: list[tuple[tuple[int, int, str], SearchHit]] = []
    for node in on_map.values():
        matched: Literal["name", "alias", "description"] | None = None
        other_name = next((a for a in sorted(aliases.get(node.id, [])) if has(a)), None)
        if has(node.name):
            matched, other_name = "name", None
        elif other_name is not None:
            matched = "alias"
        elif has(node.description):
            matched = "description"
        if matched is None:
            continue
        starts = 0 if node.name.casefold().startswith(words[0]) else 1
        hits.append(
            (
                (_RANK[matched], starts, node.name.casefold()),
                SearchHit(**summary_of(node).model_dump(), matched=matched, alias=other_name),
            )
        )
    hits.sort(key=lambda hit: hit[0])
    return [hit for _, hit in hits[:SEARCH_LIMIT]]


@router.get("/connections")
def get_connections(first: uuid.UUID, second: uuid.UUID, graph: GraphDep) -> ConnectionsOut:
    """What lies between two concepts, up to three relationships apart."""
    one, other = graph.node(first), graph.node(second)
    if one is None or other is None:
        raise ApiError(404, "node_not_found", "No such concept.")
    if first == second:
        raise ApiError(422, "same_concept", "Choose two different concepts.")
    found = graph.connections(first, second)
    ends = {first, second}
    return ConnectionsOut(
        first=summary_of(one),
        second=summary_of(other),
        between=[summary_of(node) for node in found.nodes],
        edges=[
            ConnectionEdge(
                edge_id=edge.id,
                type=RelationshipType(edge.type),
                from_id=edge.from_id,
                to_id=edge.to_id,
                status=Status(edge.status),
                is_hypothesis=Status(edge.status) is Status.HYPOTHESIS,
                evidence_count=edge.evidence_count,
            )
            for edge in found.edges
        ],
        direct=any({edge.from_id, edge.to_id} == ends for edge in found.edges),
        max_hops=MAX_HOPS,
        truncated=found.truncated,
    )


@router.get("/nodes/{node_id}")
def get_node(node_id: uuid.UUID, db: DbDep, graph: GraphDep) -> NodeDetail:
    """One concept with its neighbours."""
    node = graph.node(node_id)
    if node is None:
        raise ApiError(404, "node_not_found", "No such concept.")
    aliases = db.scalars(
        select(NodeAlias.alias).where(NodeAlias.node_id == node_id).order_by(NodeAlias.alias)
    ).all()
    chapters = load_chapters(db, graph)
    relationships = []
    for neighbour in graph.neighbours(node_id):
        status = Status(neighbour.edge.status)
        relationships.append(
            RelationshipOut(
                edge_id=neighbour.edge.id,
                type=RelationshipType(neighbour.edge.type),
                direction=neighbour.direction,
                status=status,
                status_line=rules.status_line(status),
                is_hypothesis=status is Status.HYPOTHESIS,
                evidence_count=neighbour.edge.evidence_count,
                valid_from=neighbour.edge.valid_from,
                valid_to=neighbour.edge.valid_to,
                other=summary_of(neighbour.node),
                chapters=chapters.edge(neighbour.edge.id),
                crosses=chapters.crosses(neighbour.edge),
                other_chapters=chapters.node(neighbour.node.id).chapters,
            )
        )
    return NodeDetail(
        **summary_of(node).model_dump(),
        who=node.who,
        description=node.description,
        attributes=node.attributes,
        aliases=[alias for alias in real_names(aliases) if alias != node.name],
        life_area=_home(node),
        also_in=[LifeArea(a) for a in node.also_in if a != _home(node).value and not node.is_self],
        noticed_by=[NoticedBy(n) for n in node.noticed_by],
        evidence_count=node.evidence_count,
        first_seen_at=node.first_seen_at,
        last_seen_at=node.last_seen_at,
        is_self=node.is_self,
        chapters=chapters.node(node_id).chapters,
        placed_by=chapters.node(node_id).by,
        relationships=relationships,
    )


def quotes_behind(
    db: Session, kind: Literal["node", "edge"], target_id: uuid.UUID
) -> list[EvidenceItem]:
    rows = db.execute(
        select(Evidence, Statement, Source, Segment.id)
        .join(Statement, Statement.id == Evidence.statement_id)
        .join(Source, Source.id == Statement.source_id)
        .join(Segment, Segment.id == Statement.segment_id)
        .where(Evidence.target_kind == kind, Evidence.target_id == target_id)
        .order_by(Statement.said_at, Statement.quote_start_char, Evidence.id)
    ).all()
    audio = {
        media.source_id: media.id
        for media in db.scalars(
            select(MediaFile).where(
                MediaFile.role == "audio",
                MediaFile.source_id.in_({source.id for _, _, source, _ in rows}),
            )
        )
    }
    settings = chapter_settings(db)
    return [
        EvidenceItem(
            id=evidence.id,
            stance=EvidenceStance(evidence.stance),
            basis=EvidenceBasis(evidence.basis),
            statement_id=statement.id,
            quote=statement.quote,
            text=statement.text,
            kind=StatementKind(statement.kind),
            speaker_role=SpeakerRole(statement.speaker_role),
            said_at=statement.said_at,
            start_ms=statement.start_ms,
            end_ms=statement.end_ms,
            segment_id=segment_id,
            source_id=source.id,
            source_title=source.title,
            source_kind=SourceKind(source.kind),
            source_occurred_at=source.occurred_at,
            audio_media_id=audio.get(source.id),
            about_from=statement.about_from,
            about_to=statement.about_to,
            about_time_text=statement.about_time_text,
            chapters=Told(
                statement.about_from, statement.about_to, statement.about_time_text
            ).chapters(settings),
        )
        for evidence, statement, source, segment_id in rows
    ]


@router.get("/nodes/{node_id}/evidence")
def node_evidence(node_id: uuid.UUID, db: DbDep, graph: GraphDep) -> EvidenceOut:
    """The quotes behind a concept."""
    node = graph.node(node_id)
    if node is None:
        raise ApiError(404, "node_not_found", "No such concept.")
    status = Status(node.status)
    return EvidenceOut(
        target_kind="node",
        target_id=node.id,
        title=node.name,
        status=status,
        status_line=rules.status_line(status),
        is_hypothesis=status is Status.HYPOTHESIS,
        items=quotes_behind(db, "node", node.id),
    )


def _edge_title(graph: GraphStore, edge: GraphEdge) -> str:
    source, target = graph.node(edge.from_id), graph.node(edge.to_id)
    verb = edge.type.replace("_", " ").lower()
    return f"{source.name if source else '?'} {verb} {target.name if target else '?'}"


@router.get("/edges/{edge_id}/evidence")
def edge_evidence(edge_id: uuid.UUID, db: DbDep, graph: GraphDep) -> EvidenceOut:
    """The quotes behind a relationship."""
    edge = graph.edge(edge_id)
    if edge is None:
        raise ApiError(404, "edge_not_found", "No such relationship.")
    status = Status(edge.status)
    return EvidenceOut(
        target_kind="edge",
        target_id=edge.id,
        title=_edge_title(graph, edge),
        status=status,
        status_line=rules.status_line(status),
        is_hypothesis=status is Status.HYPOTHESIS,
        items=quotes_behind(db, "edge", edge.id),
    )
