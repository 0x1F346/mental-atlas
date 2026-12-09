"""Themes (M17-T2): clusters of concepts inside each life area.

The concepts whose home is one life area, and the relationships between them, make a
small graph. Its communities are found by merging, again and again, the two groups
whose union raises modularity most, until no merge raises it. It is worked out by
code and the same graph always gives the same clusters. A cluster of fewer than
`MIN_MEMBERS` concepts is not a theme.

One area's graph is small, and an event is a hub: several feelings and behaviours
hang from it and seldom from each other. Plain modularity splits such a group down
the middle. `RESOLUTION` below 1 asks less of a merge, so what hangs from the same
events stays one theme, while two dense groups joined by a single link stay two.
Its value was chosen on the scorecard's two invented graphs (D-103): at 1 and at 0.7
the expected themes came out split, at 0.5 they came out whole. It has met no real
atlas.

Stable themes (plan v1, "The map"): each new cluster is matched to the earlier theme
it overlaps most. At an overlap of half or more it keeps that theme's id, name and
colour. Overlap is the share of the two member sets taken together that both hold.

A model names each new theme from the names and types of its members, and nothing
else of the owner's is sent. Code checks the name. When the model gives none that
can be kept, code words one from the two members with the most evidence, and the
next run asks again.

A theme is a grouping nobody stated: it is stored as a hypothesis, and its members
are what it cites.
"""

import datetime
import json
import re
import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from atlas.analysis.base import AnalysisContext, Result
from atlas.db.ids import new_id
from atlas.db.models import Theme, ThemeMember
from atlas.domain.generated.vocabulary import LifeArea, Status
from atlas.graph.store import GraphNode, GraphStore
from atlas.logging import get_logger
from atlas.pipeline.stages import StageError
from atlas.providers.base import TextBlock, ToolCall

log = get_logger("atlas.analysis")

MIN_MEMBERS = 3
RESOLUTION = 0.5
KEEP_AT_OVERLAP = 0.5
PROMPT_VERSION = "name_themes_v1"
PURPOSE = "name_themes"
MAX_NAME = 60
MODEL, CODE = "model", "code"
AREAS: tuple[str, ...] = tuple(area.value for area in LifeArea)

NAME_TOOL: dict[str, Any] = {
    "name": "name_themes",
    "description": "Give each group of atlas entries a short name.",
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["themes"],
        "properties": {
            "themes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["key", "name"],
                    "properties": {
                        "key": {"type": "string"},
                        "name": {"type": "string", "description": "Two to five plain words."},
                    },
                },
            }
        },
    },
}
# A theme's name never names a condition (rule 11). The same conditions the companion's
# guard holds Ljós to; a name with one of them is not kept and code words the name.
_CONDITION = re.compile(
    r"\b(?:disorder|syndrome|diagnos\w*|depression|depressive|adhd|ocd|ptsd|bipolar|autis\w*|"
    r"anorexi\w*|bulimi\w*|schizo\w*|bpd|dementia|narcissis\w*|psychosis|psychotic|mania|"
    r"manic|clinical\w*|patholog\w*)\b",
    re.IGNORECASE,
)


# --- Clustering ---------------------------------------------------------------


def home_of(node: GraphNode) -> str:
    return node.life_area or LifeArea.SELF.value


def communities(
    members: Sequence[uuid.UUID], links: Sequence[tuple[uuid.UUID, uuid.UUID]]
) -> list[frozenset[uuid.UUID]]:
    """The communities of one small graph, by greedy modularity. Deterministic: ties go
    to the pair that sorts first."""
    index = {node_id: i for i, node_id in enumerate(sorted(members, key=str))}
    weight: dict[tuple[int, int], float] = defaultdict(float)
    degree = [0.0] * len(index)
    for first, second in links:
        if first == second or first not in index or second not in index:
            continue
        a, b = sorted((index[first], index[second]))
        weight[(a, b)] += 1.0
        degree[a] += 1.0
        degree[b] += 1.0
    total = sum(weight.values())
    groups: dict[int, set[int]] = {i: {i} for i in range(len(index))}
    if total > 0:
        between = dict(weight)
        ends = {i: degree[i] for i in groups}
        while True:
            best: tuple[float, int, int] | None = None
            for (a, b), shared in sorted(between.items()):
                gain = shared / total - RESOLUTION * ends[a] * ends[b] / (2 * total * total)
                if gain > 1e-12 and (best is None or gain > best[0] + 1e-12):
                    best = (gain, a, b)
            if best is None:
                break
            _, keep, gone = best
            groups[keep] |= groups.pop(gone)
            ends[keep] += ends.pop(gone)
            merged: dict[tuple[int, int], float] = defaultdict(float)
            for (a, b), shared in between.items():
                a, b = (keep if a == gone else a), (keep if b == gone else b)
                if a != b:
                    merged[(min(a, b), max(a, b))] += shared
            between = dict(merged)
    ids = sorted(index, key=index.__getitem__)
    return sorted(
        (frozenset(ids[i] for i in group) for group in groups.values()),
        key=lambda group: sorted(str(node_id) for node_id in group),
    )


@dataclass(frozen=True)
class Cluster:
    area: str
    members: frozenset[uuid.UUID]


def clusters(graph: GraphStore) -> list[Cluster]:
    """Every cluster large enough to be a theme, area by area. The owner's own concept
    is in none: nearly everything hangs from it, so it would join every group."""
    by_area: dict[str, list[uuid.UUID]] = {area: [] for area in AREAS}
    home: dict[uuid.UUID, str] = {}
    for node in graph.nodes():
        if node.is_self or home_of(node) not in by_area:
            continue
        by_area[home_of(node)].append(node.id)
        home[node.id] = home_of(node)
    links: dict[str, list[tuple[uuid.UUID, uuid.UUID]]] = {area: [] for area in AREAS}
    for edge in graph.edges():
        area = home.get(edge.from_id)
        if area is not None and home.get(edge.to_id) == area:
            links[area].append((edge.from_id, edge.to_id))
    return [
        Cluster(area, group)
        for area in AREAS
        for group in communities(by_area[area], links[area])
        if len(group) >= MIN_MEMBERS
    ]


# --- Stable ids ---------------------------------------------------------------


def overlap(first: frozenset[uuid.UUID], second: frozenset[uuid.UUID]) -> float:
    return len(first & second) / len(first | second) if first | second else 0.0


def match_earlier(
    found: Sequence[Cluster], earlier: dict[uuid.UUID, tuple[str, frozenset[uuid.UUID]]]
) -> dict[int, uuid.UUID]:
    """Which earlier theme each new cluster carries on, by place in `found`. One to one:
    the pair that overlaps most is settled first."""
    pairs = sorted(
        (
            (-overlap(cluster.members, members), str(theme_id), place, theme_id)
            for place, cluster in enumerate(found)
            for theme_id, (area, members) in earlier.items()
            if area == cluster.area and overlap(cluster.members, members) >= KEEP_AT_OVERLAP
        ),
    )
    kept: dict[int, uuid.UUID] = {}
    taken: set[uuid.UUID] = set()
    for _, _, place, theme_id in pairs:
        if place not in kept and theme_id not in taken:
            kept[place] = theme_id
            taken.add(theme_id)
    return kept


# --- Naming -------------------------------------------------------------------


def load_prompt() -> str:
    path = Path(__file__).resolve().parent / "prompts" / f"{PROMPT_VERSION}.md"
    return path.read_text().strip()


def code_name(members: Sequence[GraphNode]) -> str:
    """A name from the two members with the most evidence. Used when the model gave none."""
    top = sorted(members, key=lambda node: (-node.evidence_count, node.name.lower()))[:2]
    return " and ".join(node.name for node in top)[:MAX_NAME] or "Unnamed"


def acceptable(name: str) -> bool:
    return 0 < len(name) <= MAX_NAME and not _CONDITION.search(name) and "\n" not in name


def name_with_model(
    ctx: AnalysisContext, to_name: dict[str, tuple[str, list[GraphNode]]]
) -> tuple[dict[str, str], str | None, dict[str, Any] | None]:
    """Ask the model for a name for each key. Returns the names that can be kept, the
    model that answered, and its answer as it came. A failure names nothing: the job
    still writes its themes, with names worded by code."""
    if not to_name:
        return {}, None, None
    described = json.dumps(
        [
            {
                "key": key,
                "area": area,
                "entries": [
                    {"type": node.type, "name": node.name}
                    for node in sorted(nodes, key=lambda n: (-n.evidence_count, n.name.lower()))
                ],
            }
            for key, (area, nodes) in to_name.items()
        ],
        indent=1,
    )
    settings = ctx.settings
    try:
        result = ctx.providers.extraction.call(
            ToolCall(
                settings.analysis_model or settings.small_model,
                [TextBlock(load_prompt())],
                [TextBlock(described)],
                NAME_TOOL,
                max_tokens=1000,
                purpose=PURPOSE,
                fallbacks=settings.extraction_fallbacks,
                context={
                    "keys": {key: [n.name for n in nodes] for key, (_, nodes) in to_name.items()}
                },
            )
        )
    except StageError as error:
        log.warning("analysis.themes_not_named", code=error.code, count=len(to_name))
        return {}, None, None
    names: dict[str, str] = {}
    answers = result.data.get("themes")
    for answer in answers if isinstance(answers, list) else []:
        if not isinstance(answer, dict):
            continue
        key, name = str(answer.get("key")), " ".join(str(answer.get("name") or "").split())
        if key in to_name and key not in names and acceptable(name):
            names[key] = name
    return names, result.model, result.data


# --- Reading ------------------------------------------------------------------


@dataclass(frozen=True)
class StoredTheme:
    """A theme as a reader gets it: what it is called and the concepts it cites."""

    id: uuid.UUID
    life_area: str
    name: str
    colour: int
    status: str
    members: tuple[uuid.UUID, ...]


def load(session: Session, graph: GraphStore) -> list[StoredTheme]:
    """The themes that still hold. A member the owner deleted is left out at once,
    before the job has run again (rule 19), and a theme left with fewer than
    `MIN_MEMBERS` concepts is not shown."""
    members_of: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for theme_id, node_id in session.execute(
        select(ThemeMember.theme_id, ThemeMember.node_id).order_by(ThemeMember.node_id)
    ):
        if graph.node(node_id) is not None:
            members_of[theme_id].append(node_id)
    return [
        StoredTheme(
            theme.id, theme.life_area, theme.name, theme.colour, theme.status,
            tuple(members_of[theme.id]),
        )
        for theme in session.scalars(select(Theme).order_by(Theme.life_area, Theme.colour))
        if len(members_of[theme.id]) >= MIN_MEMBERS
    ]  # fmt: skip


# --- The job ------------------------------------------------------------------


def run(ctx: AnalysisContext) -> Result:
    session, graph = ctx.session, ctx.graph
    found = clusters(graph)

    rows = {theme.id: theme for theme in session.scalars(select(Theme))}
    members_of: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for theme_id, node_id in session.execute(select(ThemeMember.theme_id, ThemeMember.node_id)):
        members_of[theme_id].add(node_id)
    earlier = {
        theme_id: (row.life_area, frozenset(members_of[theme_id])) for theme_id, row in rows.items()
    }
    kept = match_earlier(found, earlier)

    # Every member is written again under this run; a theme that is carried on keeps its row.
    session.execute(delete(ThemeMember))
    gone = set(rows) - set(kept.values())
    if gone:
        session.execute(delete(Theme).where(Theme.id.in_(gone)))
    session.flush()

    colours: dict[str, set[int]] = defaultdict(set)
    for theme_id in kept.values():
        colours[rows[theme_id].life_area].add(rows[theme_id].colour)

    nodes = {place: [graph.node(i) for i in cluster.members] for place, cluster in enumerate(found)}
    present = {place: [n for n in group if n is not None] for place, group in nodes.items()}
    # A name is asked for every new theme, and again for one whose name code worded.
    to_name = {
        f"t{place + 1}": (cluster.area, present[place])
        for place, cluster in enumerate(found)
        if place not in kept or rows[kept[place]].name_source == CODE
    }
    names, model, raw = name_with_model(ctx, to_name)

    now = datetime.datetime.now(datetime.UTC)
    renamed = 0
    for place, cluster in enumerate(found):
        key = f"t{place + 1}"
        theme = rows.get(kept[place]) if place in kept else None
        if theme is None:
            colour = next(c for c in range(len(found) + 1) if c not in colours[cluster.area])
            colours[cluster.area].add(colour)
            theme = Theme(
                id=new_id(),
                user_id=ctx.user_id,
                life_area=cluster.area,
                name=names.get(key) or code_name(present[place]),
                name_source=MODEL if key in names else CODE,
                colour=colour,
                status=Status.HYPOTHESIS.value,
                run_id=ctx.run.id,
            )
            session.add(theme)
        else:
            if key in names:
                theme.name, theme.name_source = names[key], MODEL
                renamed += 1
            theme.run_id = ctx.run.id
            theme.updated_at = now
        session.flush()
        session.add_all(
            ThemeMember(user_id=ctx.user_id, theme_id=theme.id, node_id=node_id, run_id=ctx.run.id)
            for node_id in sorted(cluster.members, key=str)
        )
    session.flush()
    return Result(
        counts={
            "themes": len(found),
            "kept": len(kept),
            "new": len(found) - len(kept),
            "removed": len(gone),
            "members": sum(len(cluster.members) for cluster in found),
            "named_by_model": len(names),
            "renamed": renamed,
        },
        model=model,
        prompt_version=PROMPT_VERSION if to_name else None,
        raw_output=raw,
    )
