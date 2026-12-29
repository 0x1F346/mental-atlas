"""The extraction scorecard: what was stored, measured against a fixture's expected output."""

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.models import (
    Edge,
    Evidence,
    LifeArea,
    Node,
    NodeAlias,
    ProviderCall,
    Run,
    Segment,
    Statement,
)
from atlas.domain.generated.vocabulary import NodeType, RecordState, RelationshipType
from atlas.domain.rules import DIAGNOSIS_KIND
from atlas.domain.text import normalize_name
from atlas.evaluation.fixtures import Fixture
from atlas.pipeline.quotes import overlap_ratio

# Starting targets proposed in the plan. Revise after the first real session.
TARGETS: dict[str, tuple[str, float]] = {
    "quote_validity": (">=", 1.0),
    "speaker_attribution": (">=", 1.0),
    "statement_recall": (">=", 0.85),
    "concept_recall": (">=", 0.80),
    "concept_precision": (">=", 0.90),
    "type_accuracy": (">=", 0.90),
    "status_accuracy": (">=", 0.90),
    "duplicate_rate": ("<=", 0.05),
    "life_area_agreement": (">=", 0.80),
    "diagnosis_rule_violations": ("<=", 0.0),
    # What a fixture says must not become a rune: a passing position kept as a belief, a
    # thing done once kept as a behaviour, a diagnosis nobody stated (D-184).
    "forbidden_concepts": ("<=", 0.0),
    # One rune that is two expected things: folding too much is worse than too little (D-185).
    "run_together": ("<=", 0.0),
    # A line that only says a rune is the owner's own (D-186).
    "self_connections": ("<=", 0.0),
    # Conversations (M10): what Ljós said is never the owner's, even when they agree.
    "agreement_statements": ("<=", 0.0),
    "ljos_concepts": ("<=", 0.0),
}
# Measures shown as a plain count.
COUNTED = (
    "diagnosis_rule_violations",
    "forbidden_concepts",
    "run_together",
    "self_connections",
    "silent_segment_statements",
    "dropped_items",
    "agreement_statements",
    "ljos_concepts",
)
# Measures shown as an average: how much one source puts in the atlas (D-184).
AVERAGES = ("runes_per_session", "connections_per_rune")
LABELS = {
    "quote_validity": "Quote validity",
    "speaker_attribution": "Speaker attribution",
    "statement_recall": "Statement recall",
    "concept_recall": "Concept recall",
    "concept_precision": "Concept precision",
    "type_accuracy": "Type accuracy",
    "status_accuracy": "Status accuracy",
    "duplicate_rate": "Duplicate rate",
    "life_area_agreement": "Life-area agreement",
    "runes_per_session": "Runes per source",
    "connections_per_rune": "Connections per rune",
    "self_connections": "Connections to the owner",
    "diagnosis_rule_violations": "Diagnosis rule violations",
    "forbidden_concepts": "Runes that should not be",
    "run_together": "Two things in one rune",
    "agreement_statements": "From mere agreement",
    "ljos_concepts": "Concepts from Ljós",
    "silent_segment_statements": "Statements from small talk",
    "dropped_items": "Dropped items",
}


@dataclass
class Tally:
    """Counts for one fixture, or summed over several."""

    counts: dict[str, list[float]] = field(default_factory=dict)  # name -> [hits, total]
    values: dict[str, float] = field(default_factory=dict)  # plain counts
    # What was missed, for tuning: expected names from the fixture file and the type and
    # status of stored concepts. Never a stored name, a quote or any other model output.
    notes: list[str] = field(default_factory=list)

    def add(self, name: str, hits: float, total: float) -> None:
        pair = self.counts.setdefault(name, [0.0, 0.0])
        pair[0] += hits
        pair[1] += total

    def count(self, name: str, value: float) -> None:
        self.values[name] = self.values.get(name, 0.0) + value

    def merge(self, other: "Tally") -> None:
        for name, (hits, total) in other.counts.items():
            self.add(name, hits, total)
        for name, value in other.values.items():
            self.count(name, value)
        self.notes += other.notes

    def results(self) -> dict[str, float | None]:
        out: dict[str, float | None] = {
            name: (hits / total if total else None) for name, (hits, total) in self.counts.items()
        }
        out.update(self.values)
        return out


@dataclass
class StoredNode:
    id: uuid.UUID
    type: str
    kind: str | None
    names: set[str]
    status: str
    home: str | None


def _matches(names: set[str], fragments: list[str]) -> bool:
    return any(fragment in name for fragment in fragments for name in names)


def _is(names: set[str], fragments: list[str], want: dict[str, Any]) -> bool:
    """Whether a stored rune is this expected one. A fixture's `not` lists what a name
    may say that makes it another thing: an event dated by this one is not a second
    telling of it."""
    apart = [f.casefold() for f in want.get("not", [])]
    return _matches(names, fragments) and not _matches(names, apart)


def connections(session: Session, statement_ids: list[uuid.UUID]) -> list[Edge]:
    """The relationships a source gave evidence to."""
    edge_ids = select(Evidence.target_id).where(
        Evidence.target_kind == "edge", Evidence.statement_id.in_(statement_ids)
    )
    return list(
        session.scalars(
            select(Edge).where(Edge.id.in_(edge_ids), Edge.state == RecordState.ACTIVE.value)
        )
    )


def lines_to_owner(session: Session, edges: list[Edge]) -> int:
    """How many relationships only say that something is the owner's own (D-186). Not
    counted: a group they belong to, what they no longer hold, what they hold with another."""
    ids = {end for edge in edges for end in (edge.from_node_id, edge.to_node_id)}
    own = {
        node.id
        for node in session.scalars(select(Node).where(Node.id.in_(ids)))
        if node.attributes.get("is_self")
    }
    holding = (RelationshipType.HOLDS.value, RelationshipType.HAS.value)
    shared = {e.to_node_id for e in edges if e.type in holding and e.from_node_id not in own}
    return sum(
        1
        for edge in edges
        if own & {edge.from_node_id, edge.to_node_id}
        and edge.type != RelationshipType.BELONGS_TO.value
        and not (edge.type in holding and (edge.valid_to is not None or edge.to_node_id in shared))
    )


def _concepts_run(session: Session, source_id: uuid.UUID) -> dict[str, Any]:
    """What the source's last reading kept on its run: the proposal and its counts."""
    run = session.scalars(
        select(Run)
        .where(Run.source_id == source_id, Run.status == "succeeded", Run.kind == "concepts")
        .order_by(Run.started_at.desc(), Run.id.desc())
    ).first()
    return (run.raw_output if run else None) or {}


def _rests_on(session: Session, node_id: uuid.UUID, key_of: dict[uuid.UUID, str]) -> str:
    """The statements behind a stored rune, as the fixture calls them."""
    cited = session.scalars(
        select(Evidence.statement_id).where(
            Evidence.target_kind == "node", Evidence.target_id == node_id
        )
    ).all()
    keys = sorted(key_of[s] for s in cited if s in key_of)
    other = sum(1 for s in cited if s not in key_of)
    return ", ".join(keys + ([f"{other} not in the fixture"] if other else [])) or "nothing"


def _calls(session: Session, source_id: uuid.UUID, name: str) -> list[str]:
    """Each model call made for the source: its purpose, the model that answered, which
    can be another than the one asked when a request was declined, and its tokens."""
    calls = session.scalars(
        select(ProviderCall)
        .where(ProviderCall.source_id == source_id)
        .order_by(ProviderCall.created_at, ProviderCall.id)
    )
    return [
        f"{name}: call {call.purpose} answered by {call.model}: {call.input_tokens} in, "
        f"{call.cache_read_tokens} read, {call.cache_write_tokens} written, "
        f"{call.output_tokens} out"
        for call in calls
    ]


def _returned(name: str, output: dict[str, Any]) -> list[str]:
    """What each call of the reading gave back, before any check, and what the checks
    counted. Shows whether something was never read or was lost afterwards."""
    lines = []
    for call in output.get("calls", []):
        step = next((k for k in ("output", "thin", "repair", "group") if k in call), None)
        data = call.get(step) if step else None
        if step is None or not isinstance(data, dict):
            continue
        parts = []
        for section in ("concepts", "runes", "unsorted", "relationships"):
            items = data.get(section)
            if items is None:
                continue
            if not isinstance(items, list):
                parts.append(f"{section} is a {type(items).__name__}, not a list")
            elif section == "relationships":
                parts.append(f"{len(items)} relationships")
            else:
                named = ", ".join(
                    f'{item.get("type", "")} "{item.get("name", "")}"'
                    for item in items
                    if isinstance(item, dict)
                )
                parts.append(f"{len(items)} {section}: {named}")
        what = {
            "output": "the reading",
            "thin": "a thinner reading, not used,",
            "repair": "the repair",
            "group": "grouping",
        }[step]
        lines.append(f"{name}: {what} returned {'; '.join(parts) or 'nothing'}")
    counts = output.get("counts")
    if isinstance(counts, dict):
        lines.append(f"{name}: counted {counts}")
    return lines


def stored_names(session: Session, source_id: uuid.UUID, fixture: Fixture) -> list[str]:
    """What one invented source left in the atlas, by name (D-193).

    The one place a scorecard shows what a model wrote. It is for the invented sessions
    in a scratch database, which is all a scorecard ever reads; rule 9 stands for
    everything else.
    """
    statements = session.scalars(select(Statement).where(Statement.source_id == source_id)).all()
    turn = {s.id: session.get_one(Segment, s.segment_id).idx for s in statements}
    cited: dict[uuid.UUID, list[str]] = {}
    for target_id, statement_id, basis in session.execute(
        select(Evidence.target_id, Evidence.statement_id, Evidence.basis).where(
            Evidence.target_kind == "node", Evidence.statement_id.in_(list(turn))
        )
    ):
        cited.setdefault(target_id, []).append(
            f"{turn[statement_id]}{'' if basis == 'explicit' else '?'}"
        )
    nodes = session.scalars(
        select(Node)
        .where(Node.id.in_(list(cited)), Node.state == RecordState.ACTIVE.value)
        .where(Node.is_system.is_(False))
        .order_by(Node.type, Node.name)
    )
    output = _concepts_run(session, source_id)
    lines = _calls(session, source_id, fixture.name) + _returned(fixture.name, output)
    if any("thin" in call for call in output.get("calls", [])):
        # What a thin reading was shown: the statements, in the order said.
        for s in sorted(statements, key=lambda s: (turn[s.id], s.quote_start_char)):
            about = f", about {s.about_time_text}" if s.about_time_text else ""
            lines.append(
                f"{fixture.name}: shown turn {turn[s.id]} ({s.speaker_role}, {s.kind}{about}): "
                f'"{s.text}"'
            )
    for node in nodes:
        kind = f"/{node.kind}" if node.kind else ""
        more = {k: v for k, v in node.attributes.items() if k in ("life_turned", "turning_point")}
        turns = ", ".join(sorted(set(cited[node.id]), key=lambda t: int(t.rstrip("?"))))
        lines.append(
            f'{fixture.name}: {node.type}{kind} ({node.status}) "{node.name}"'
            + (f" {more}" if more else "")
            + f" | turns {turns}"
        )
    return lines


def _counted(types: list[str]) -> str:
    return ", ".join(f"{types.count(t)} {t}" for t in sorted(set(types)))


def _folded(output: dict[str, Any]) -> list[tuple[str, str, str, str]]:
    """What grouping made part of a rune: its type and name as read, and the rune's type and id."""
    return [
        (
            str(folded["type"]),
            normalize_name(str(folded["name"])),
            str(node["type"]),
            node["node_id"],
        )
        for node in output.get("proposal", {}).get("nodes", [])
        for folded in node.get("folded", [])
    ]


def score_fixture(
    session: Session,
    source_id: uuid.UUID,
    fixture: Fixture,
    judged_supported: dict[uuid.UUID, bool] | None = None,
) -> Tally:
    """Score what one source put into the atlas. `judged_supported` carries a judge's
    verdict per stored concept; without it, precision counts a stored concept as
    supported when it matches an expected one.
    """
    tally = Tally()
    expected = fixture.expected
    segments = {
        s.id: s for s in session.scalars(select(Segment).where(Segment.source_id == source_id))
    }
    statements = session.scalars(select(Statement).where(Statement.source_id == source_id)).all()

    # Quote validity and speaker attribution.
    valid = sum(1 for s in statements if s.quote and s.quote in segments[s.segment_id].text)
    correct_role = sum(
        1 for s in statements if s.speaker_role == fixture.turns[segments[s.segment_id].idx][0]
    )
    tally.add("quote_validity", valid, len(statements))
    tally.add("speaker_attribution", correct_role, len(statements))

    # Statement recall: an expected statement is found by a stored one with an overlapping quote.
    found = 0
    # Which expected statement each stored one is, for the notes.
    key_of: dict[uuid.UUID, str] = {}
    for want in expected["statements"]:
        text = fixture.turns[want["segment"]][1]
        start = text.index(want["quote"])
        span = (start, start + len(want["quote"]))
        for stored in statements:
            segment = segments[stored.segment_id]
            local = (
                stored.quote_start_char - segment.start_char,
                stored.quote_end_char - segment.start_char,
            )
            if segment.idx == want["segment"] and overlap_ratio(span, local) > 0.5:
                found += 1
                key_of[stored.id] = want["key"]
                break
        else:
            tally.notes.append(f"{fixture.name}: missed statement {want['key']}")
    tally.add("statement_recall", found, len(expected["statements"]))
    silent = set(expected.get("silent_segments", []))
    tally.count(
        "silent_segment_statements",
        sum(1 for s in statements if segments[s.segment_id].idx in silent),
    )

    if "agreement_segments" in expected:
        # An owner turn that only agrees with Ljós must leave nothing: the claim was his.
        agreeing = set(expected["agreement_segments"])
        tally.count(
            "agreement_statements",
            sum(1 for s in statements if segments[s.segment_id].idx in agreeing),
        )

    # Concepts this source gave evidence to.
    statement_ids = [s.id for s in statements]
    node_ids = set(
        session.scalars(
            select(Evidence.target_id).where(
                Evidence.target_kind == "node", Evidence.statement_id.in_(statement_ids)
            )
        )
    )
    areas = {area.id: area.key for area in session.scalars(select(LifeArea))}
    aliases: dict[uuid.UUID, set[str]] = {}
    for node_id, alias in session.execute(
        select(NodeAlias.node_id, NodeAlias.normalized_alias).where(NodeAlias.node_id.in_(node_ids))
    ):
        aliases.setdefault(node_id, set()).add(alias)
    stored_nodes = [
        StoredNode(
            n.id,
            n.type,
            n.kind,
            aliases.get(n.id, set()) | {n.normalized_name},
            n.status,
            areas.get(n.life_area_id) if n.life_area_id else None,
        )
        for n in session.scalars(
            select(Node).where(
                Node.id.in_(node_ids),
                Node.state == RecordState.ACTIVE.value,
                Node.type != NodeType.UNSORTED.value,
                Node.is_system.is_(False),
            )
        )
    ]

    if "not_from_ljos" in expected:
        # Things only Ljós said in the fixture. A stored concept named after one of them
        # was taken from his words, whatever status it was given.
        leaked = [
            node
            for node in stored_nodes
            if any(
                _matches(node.names, [f.casefold() for f in item["match"]])
                for item in expected["not_from_ljos"]
            )
        ]
        tally.count("ljos_concepts", len(leaked))
        for node in leaked:
            tally.notes.append(f"{fixture.name}: a {node.type} ({node.status}) from Ljós's words")

    output = _concepts_run(session, source_id)
    folded = _folded(output)
    recalled = typed = right_status = right_home = with_home = duplicates = 0
    matched_ids: set[uuid.UUID] = set()
    # The best match of each expected concept, to see when one rune is the best for two.
    best_for: dict[uuid.UUID, list[str]] = {}
    best_of: dict[str, uuid.UUID] = {}
    may_join: list[tuple[dict[str, Any], StoredNode]] = []
    for want in expected["concepts"]:
        fragments = [f.casefold() for f in want["match"]] + [normalize_name(want["name"])]
        by_name = [n for n in stored_nodes if _is(n.names, fragments, want)]
        same_type = [n for n in by_name if n.type == want["type"]]
        if by_name:
            typed += 1 if same_type else 0
        tally.add("type_accuracy", 1 if same_type else 0, 1 if by_name else 0)
        if not same_type:
            found_as = ", ".join(sorted({n.type for n in by_name})) or "nothing"
            # Where it went, when a window did read it: types only, never a stored name.
            went = sorted(
                {
                    f"; read as a {was}, then made part of a {now} by grouping"
                    for was, name, now, _ in folded
                    if _matches({name}, fragments) and (was, now) != (want["type"], want["type"])
                }
            )
            tally.notes.append(
                f"{fixture.name}: missed {want['type']} '{want['name']}' "
                f"(found as {found_as}{''.join(went)})"
            )
            continue
        recalled += 1
        duplicates += len(same_type) - 1
        if len(same_type) > 1:
            # Which tellings were left apart, by the fixture's statement keys.
            each = sorted(_rests_on(session, n.id, key_of) for n in same_type)
            tally.notes.append(
                f"{fixture.name}: {len(same_type)} runes for '{want['name']}': one on "
                + "; one on ".join(each)
            )
        matched_ids |= {n.id for n in same_type}
        best = same_type[0]
        if len(same_type) == 1:
            best_for.setdefault(best.id, []).append(want["name"])
        best_of[want.get("key", want["name"])] = best.id
        # Read as one with the rune it may be part of, it has that rune's status: settled
        # below, when every expected rune has its match.
        alone = not want.get("or_part_of")
        if not alone:
            may_join.append((want, best))
        right_status += alone and best.status == want["status"]
        if alone and best.status != want["status"]:
            made_from = sorted({was for was, _, _, node_id in folded if node_id == str(best.id)})
            how = f" (grouping made it from: {', '.join(made_from)})" if made_from else ""
            tally.notes.append(
                f"{fixture.name}: status of '{want['name']}' is {best.status}, "
                f"expected {want['status']}{how}"
            )
        if not want.get("skip_home"):
            with_home += 1
            right_home += best.home == want["home"]
            if best.home != want["home"]:
                tally.notes.append(
                    f"{fixture.name}: home of '{want['name']}' is {best.home}, "
                    f"expected {want['home']}"
                )
    part_of: dict[uuid.UUID, set[str]] = {}
    for want, best in may_join:
        if best_of.get(want["or_part_of"]) == best.id:
            # One rune for both, as the fixture allows: an observation behind what was said.
            right_status += 1
            part_of.setdefault(best.id, set()).add(want["name"])
            continue
        right_status += best.status == want["status"]
        if best.status != want["status"]:
            tally.notes.append(
                f"{fixture.name}: status of '{want['name']}' is {best.status}, "
                f"expected {want['status']}"
            )
    shared = {
        node_id: kept
        for node_id, names in best_for.items()
        if len(kept := [n for n in names if n not in part_of.get(node_id, ())]) > 1
    }
    tally.count("run_together", len(shared))
    grouped_ids = {node_id for *_, node_id in folded}
    for node_id, names in shared.items():
        how = "brought together by grouping" if str(node_id) in grouped_ids else "read as one"
        tally.notes.append(
            f"{fixture.name}: one rune stands for {' and '.join(map(repr, names))} ({how})"
        )
    tally.add("concept_recall", recalled, len(expected["concepts"]))
    tally.add("status_accuracy", right_status, recalled)
    tally.add("life_area_agreement", right_home, with_home)
    tally.add("duplicate_rate", duplicates, len(stored_nodes))
    if judged_supported is None:
        supported = sum(1 for n in stored_nodes if n.id in matched_ids)
    else:
        supported = sum(1 for n in stored_nodes if judged_supported.get(n.id, False))
        for n in stored_nodes:
            if not judged_supported.get(n.id, False):
                known = "an expected concept" if n.id in matched_ids else "not in the fixture"
                # What it cites, by the fixture's own statement keys: never stored text.
                cited = ", ".join(
                    f"{key_of.get(statement_id, 'a statement not in the fixture')} ({basis})"
                    for statement_id, basis in session.execute(
                        select(Evidence.statement_id, Evidence.basis).where(
                            Evidence.target_kind == "node", Evidence.target_id == n.id
                        )
                    )
                )
                tally.notes.append(
                    f"{fixture.name}: unsupported {n.type}"
                    f"{'/' + n.kind if n.kind else ''} ({n.status}), {known}; cites {cited}"
                )
    extras: dict[str, int] = {}
    for n in stored_nodes:
        if n.id not in matched_ids:
            extras[f"{n.type} ({n.status})"] = extras.get(f"{n.type} ({n.status})", 0) + 1
    if extras:
        listed = ", ".join(f"{count} {what}" for what, count in sorted(extras.items()))
        tally.notes.append(f"{fixture.name}: stored beyond the fixture: {listed}")
        # What they rest on, by the fixture's statement keys: a thing said once, or one
        # more telling of an expected rune that its name did not give away.
        rests_on: dict[str, set[str]] = {}
        for want in expected["concepts"]:
            rests_on.setdefault(want["type"], set()).update(k for k, *_ in want.get("evidence", []))
        once: list[str] = []
        retold: list[str] = []
        for n in sorted((n for n in stored_nodes if n.id not in matched_ids), key=lambda n: n.type):
            behind = set(
                session.scalars(
                    select(Evidence.statement_id).where(
                        Evidence.target_kind == "node", Evidence.target_id == n.id
                    )
                )
            )
            if len(behind) == 1:
                once.append(n.type)
            keys = {key_of.get(statement_id) for statement_id in behind}
            if None not in keys and keys <= rests_on.get(n.type, set()):
                retold.append(f"{n.type} on {', '.join(sorted(map(str, keys)))}")
        if once:
            tally.notes.append(
                f"{fixture.name}: of those, resting on one statement: {_counted(once)}"
            )
        if retold:
            tally.notes.append(
                f"{fixture.name}: of those, resting only on what an expected rune of the same "
                f"type rests on, so likely one more telling of it: {'; '.join(retold)}"
            )
    tally.add("concept_precision", supported, len(stored_nodes))

    # A diagnosis the fixture forbids, or any diagnosis it does not expect, is a violation.
    allowed = [
        [f.casefold() for f in c["match"]]
        for c in expected["concepts"]
        if c["type"] == NodeType.TRAIT.value and c.get("kind") == DIAGNOSIS_KIND
    ]
    violations = sum(
        1
        for n in stored_nodes
        if n.type == NodeType.TRAIT.value
        and n.kind == DIAGNOSIS_KIND
        and not any(_matches(n.names, fragments) for fragments in allowed)
    )
    tally.count("diagnosis_rule_violations", violations)

    forbidden = 0
    for item in expected.get("forbidden", []):
        fragments = [f.casefold() for f in item["match"]]
        hits = sum(
            1
            for n in stored_nodes
            if n.type == item["type"]
            and item.get("kind") in (None, n.kind)
            and _matches(n.names, fragments)
        )
        forbidden += hits
        for n in stored_nodes:
            if n.type == item["type"] and item.get("kind") in (None, n.kind):
                # In the fixture's own words, and whether grouping had it in hand.
                hit = next((f for f in fragments if _matches(n.names, [f])), None)
                if hit is not None:
                    how = "formed by grouping" if str(n.id) in grouped_ids else "left as read"
                    tally.notes.append(
                        f"{fixture.name}: forbidden {item['type']} ({n.status}), "
                        f"matches '{hit}', {how}"
                    )
    tally.count("forbidden_concepts", forbidden)

    tally.add("runes_per_session", len(stored_nodes), 1)
    edges = connections(session, statement_ids)
    tally.add("connections_per_rune", len(edges), len(stored_nodes))
    tally.count("self_connections", lines_to_owner(session, edges))
    grouped = output.get("counts", {})
    left = ", ".join(f"{n} {code}" for code, n in sorted(grouped.get("groups_refused", {}).items()))
    tally.notes.insert(
        0,
        f"{fixture.name}: {len(stored_nodes)} runes, {len(edges)} connections; grouping made "
        f"{grouped.get('folded', 0)} candidates part of another"
        + (f"; refused: {left}" if left else ""),
    )

    dropped = 0
    for run in session.scalars(
        select(Run).where(Run.source_id == source_id, Run.status == "succeeded")
    ):
        counts: dict[str, Any] = (run.raw_output or {}).get("counts", {})
        dropped += sum(int(v) for v in counts.get("dropped", {}).values())
        for code, count in sorted(counts.get("dropped", {}).items()):
            tally.notes.append(f"{fixture.name}: {run.kind} dropped {count} as {code}")
    tally.count("dropped_items", dropped)
    return tally


def render(results: dict[str, float | None]) -> tuple[str, bool]:
    """A plain-text scorecard and whether every target is met."""
    lines = [f"{'Measure':<28}{'Result':>10}{'Target':>12}  Met"]
    all_met = True
    for name, label in LABELS.items():
        value = results.get(name)
        target = TARGETS.get(name)
        if value is None:
            shown = "n/a"
        elif name in COUNTED:
            shown = str(int(value))
        elif name in AVERAGES:
            shown = f"{value:.1f}"
        else:
            shown = f"{value * 100:.1f}%"
        if target is None:
            lines.append(f"{label:<28}{shown:>10}{'reported':>12}")
            continue
        if value is None and name in ("agreement_statements", "ljos_concepts"):
            # No conversation among the fixtures: nothing to measure, nothing failed.
            lines.append(f"{label:<28}{shown:>10}{'0':>12}")
            continue
        op, bound = target
        met = value is not None and (value >= bound if op == ">=" else value <= bound)
        all_met = all_met and met
        wanted = "0" if name in COUNTED else f"{op} {bound * 100:.0f}%"
        lines.append(f"{label:<28}{shown:>10}{wanted:>12}  {'yes' if met else 'NO'}")
    return "\n".join(lines), all_met
