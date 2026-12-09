"""Patterns (M17-T3): sequences that recur across events.

What happened in one event is read from the graph as an ordered list of steps: the
feelings, sensations, beliefs and behaviours that `OCCURRED_IN` it, by the order the
link carries, and what a `LED_TO` link places in it. A `LED_TO` link orders its two
ends when it records this event, or records none and both ends are in this event.

A pattern is a run of two or more steps that appears, in that order, in two or more
events whose evidence comes from two or more sources. One event told in two sittings
is not a recurrence, and neither are two events told in one sitting.

Candidates are the longest sequence each pair of events shares. A candidate that is
part of a longer one seen in exactly the same events says nothing more and is left
out; one seen in more events than the longer one is kept beside it.

A pattern is something the job noticed, so it is stored as a hypothesis. It cites
its steps (`HAS_STEP`, in order) and the events it was seen in (`SEEN_IN`), and each
of those opens to its own quotes. Its name is built by code from the names of its
steps; no model is asked.
"""

import heapq
import itertools
import uuid
from collections import defaultdict
from dataclasses import dataclass

from atlas.analysis import derived
from atlas.analysis.base import AnalysisContext, Result
from atlas.analysis.derived import Draft, Link
from atlas.domain.generated.vocabulary import NodeType, RelationshipType, Status
from atlas.graph.store import GraphStore

MIN_STEPS = 2
MIN_EVENTS = 2
MIN_SOURCES = 2
HAS_STEP = RelationshipType.HAS_STEP.value
SEEN_IN = RelationshipType.SEEN_IN.value
# A pattern is the same pattern while its steps are; where it was seen may grow.
SAME_BY = frozenset({HAS_STEP})

type Steps = tuple[uuid.UUID, ...]


@dataclass(frozen=True)
class EventSteps:
    event_id: uuid.UUID
    steps: Steps
    sources: frozenset[uuid.UUID]


@dataclass(frozen=True)
class Found:
    steps: Steps
    events: tuple[uuid.UUID, ...]
    sources: frozenset[uuid.UUID]


def _ordered(order: dict[uuid.UUID, int | None], before: set[tuple[uuid.UUID, uuid.UUID]]) -> Steps:
    """The steps of one event in order: no step comes before one that led to it; among
    those free to come next, the one with the lowest stated order, then by id."""

    def rank(step: uuid.UUID) -> tuple[int, int, str]:
        stated = order[step]
        return (0, stated, str(step)) if stated is not None else (1, 0, str(step))

    after: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    waiting = dict.fromkeys(order, 0)
    stated = sorted((s for s in order if order[s] is not None), key=rank)
    pairs = set(before) | {(a, b) for a, b in itertools.pairwise(stated) if order[a] != order[b]}
    for first, second in pairs:
        if first != second and first in order and second in order and second not in after[first]:
            after[first].add(second)
            waiting[second] += 1
    ready = [(rank(step), step) for step, count in waiting.items() if count == 0]
    heapq.heapify(ready)
    out: list[uuid.UUID] = []
    while ready:
        _, step = heapq.heappop(ready)
        out.append(step)
        for following in after[step]:
            waiting[following] -= 1
            if waiting[following] == 0:
                heapq.heappush(ready, (rank(following), following))
    # Links that contradict each other leave a loop; what is in it follows in plain order.
    out += sorted((step for step in order if step not in set(out)), key=rank)
    return tuple(out)


def event_steps(graph: GraphStore) -> list[EventSteps]:
    """Every event with two or more steps, and the sources that tell of it."""
    events = {n.id for n in graph.nodes() if n.type == NodeType.EVENT.value}
    owner = {n.id for n in graph.nodes() if n.is_self}
    order: dict[uuid.UUID, dict[uuid.UUID, int | None]] = defaultdict(dict)
    before: dict[uuid.UUID, set[tuple[uuid.UUID, uuid.UUID]]] = defaultdict(set)
    sources: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    led_to = []
    for edge in graph.edges():
        if edge.type == RelationshipType.OCCURRED_IN.value and edge.to_id in events:
            position = edge.attributes.get("order")
            stated = int(position) if isinstance(position, int | float) else None
            if edge.from_id not in owner:
                order[edge.to_id][edge.from_id] = stated
                sources[edge.to_id] |= graph.sources(edge.id)
        elif edge.type == RelationshipType.LED_TO.value:
            led_to.append(edge)
    for edge in led_to:
        ends = {edge.from_id, edge.to_id}
        if ends & owner or ends & events:
            continue
        if edge.context_event_id in events:
            event_id = edge.context_event_id
            assert event_id is not None
            for step in (edge.from_id, edge.to_id):
                order[event_id].setdefault(step, None)
            before[event_id].add((edge.from_id, edge.to_id))
            sources[event_id] |= graph.sources(edge.id)
        elif edge.context_event_id is None:
            for event_id, members in order.items():
                if ends <= set(members):
                    before[event_id].add((edge.from_id, edge.to_id))
    return [
        EventSteps(
            event_id,
            _ordered(order[event_id], before[event_id]),
            frozenset(sources[event_id] | graph.sources(event_id)),
        )
        for event_id in sorted(order, key=str)
        if len(order[event_id]) >= MIN_STEPS
    ]


def shared(first: Steps, second: Steps) -> Steps:
    """The longest run of steps both lists hold in the same order."""
    rows, cols = len(first), len(second)
    best = [[0] * (cols + 1) for _ in range(rows + 1)]
    for i in range(rows - 1, -1, -1):
        for j in range(cols - 1, -1, -1):
            best[i][j] = (
                best[i + 1][j + 1] + 1
                if first[i] == second[j]
                else max(best[i + 1][j], best[i][j + 1])
            )
    out, i, j = [], 0, 0
    while i < rows and j < cols:
        if first[i] == second[j]:
            out.append(first[i])
            i, j = i + 1, j + 1
        elif best[i + 1][j] >= best[i][j + 1]:
            i += 1
        else:
            j += 1
    return tuple(out)


def within(part: Steps, whole: Steps) -> bool:
    """Whether `whole` holds every step of `part`, in order."""
    rest = iter(whole)
    return all(step in rest for step in part)


def mine(events: list[EventSteps]) -> list[Found]:
    candidates = {
        common
        for place, first in enumerate(events)
        for second in events[place + 1 :]
        if len(common := shared(first.steps, second.steps)) >= MIN_STEPS
    }
    seen_in = {
        steps: tuple(event.event_id for event in events if within(steps, event.steps))
        for steps in candidates
    }
    sources_of = {event.event_id: event.sources for event in events}
    found = []
    for steps in sorted(candidates, key=lambda s: (-len(s), [str(step) for step in s])):
        where = seen_in[steps]
        sources = frozenset().union(*(sources_of[event_id] for event_id in where))
        if len(where) < MIN_EVENTS or len(sources) < MIN_SOURCES:
            continue
        if any(
            other != steps and seen_in[other] == where and within(steps, other)
            for other in candidates
        ):
            continue
        found.append(Found(steps, where, sources))
    return found


def name_of(graph: GraphStore, steps: Steps) -> str:
    names = [node.name for step in steps if (node := graph.node(step)) is not None]
    return ", then ".join(names)


def run(ctx: AnalysisContext) -> Result:
    events = event_steps(ctx.graph)
    found = mine(events)
    drafts = [
        Draft(
            name=name_of(ctx.graph, pattern.steps),
            status=Status.HYPOTHESIS.value,
            links=(
                *(Link(HAS_STEP, step, place) for place, step in enumerate(pattern.steps, 1)),
                *(Link(SEEN_IN, event_id) for event_id in pattern.events),
            ),
        )
        for pattern in found
    ]
    counts = derived.replace(ctx, NodeType.PATTERN, drafts, SAME_BY)
    return Result(counts={"patterns": counts.pop("written"), **counts, "events": len(events)})
