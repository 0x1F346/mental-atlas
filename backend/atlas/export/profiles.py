"""Curated exports (M19-T3): a named part of the atlas, made to be shared.

A curated export is a filter over the atlas, not a copy of the space. By default it
holds no quotes and no other people. It is built from the atlas only, read as every
other reader reads it: what the owner deleted, what review rejected, the record of
edits and what the analysis jobs derived are never in it. Nothing else in the space
is read at all, so a table added later (journeys, medication) is left out until a
profile is made to choose it.

Journey records are left out by default (plan v2 section 9.8). The journey tables are
never read. What the owner wrote or recorded around a journey is a source, and what
the atlas learned from such sources alone is left out too: a concept or a
relationship known only from them, and every quote from them. `sources` is read for
that one mark and nothing else.

    manifest.json   what this is, the choices made, and how much was left out
    profile.json    the concepts and how they connect
    profile.md      the same, to read
"""

import datetime
import json
import re
import uuid
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.models import Edge, Evidence, LifeArea, Node, NodeAlias, Source, Statement
from atlas.domain.generated.vocabulary import (
    DERIVED_TYPES,
    VOCABULARY_VERSION,
    NodeType,
    RecordState,
)
from atlas.export.archive import FORMAT, FORMAT_VERSION, MANIFEST

PROFILE_JSON = "profile.json"
PROFILE_MD = "profile.md"
# The only tables a curated export reads. A test holds the list to this.
READS = frozenset(
    {"nodes", "node_aliases", "edges", "evidence", "statements", "life_areas", "sources"}
)
# On a source written or recorded around a journey (`atlas.journeys.library.MARK`).
JOURNEY_MARK = "journey"
# The concept types that are other people.
PEOPLE = frozenset({NodeType.PERSON.value, NodeType.GROUP.value})

TYPE_HEADINGS: dict[str, str] = {
    "value": "Values",
    "need": "Needs",
    "trait": "Traits",
    "feeling": "Feelings",
    "sensation": "Sensations",
    "belief": "Beliefs",
    "behaviour": "Behaviours",
    "goal": "Goals",
    "role": "Roles",
    "situation": "Situations",
    "event": "Events",
    "person": "People",
    "group": "Groups",
}
STATUS_WORDS: dict[str, str] = {
    "stated": "stated: I have said this myself",
    "observed": "observed: my therapist has named this; I have not",
    "hypothesis": "hypothesis: a guess the AI drew; nobody has said it",
}
SPEAKERS: dict[str, str] = {"self": "me", "therapist": "my therapist"}


@dataclass(frozen=True)
class Profile:
    key: str
    name: str
    about: str
    types: frozenset[str]


def _profile(key: str, name: str, about: str, *types: NodeType) -> Profile:
    return Profile(key, name, about, frozenset(t.value for t in types))


PROFILES: dict[str, Profile] = {
    profile.key: profile
    for profile in (
        _profile(
            "values_needs_traits",
            "Values, needs and traits",
            "What matters to you, what you need and what you are like.",
            NodeType.VALUE, NodeType.NEED, NodeType.TRAIT,
        ),
        _profile(
            "inner_workings",
            "Feelings, beliefs and behaviours",
            "What you feel, what you believe and what you do with it.",
            NodeType.FEELING, NodeType.SENSATION, NodeType.BELIEF, NodeType.BEHAVIOUR,
        ),
        _profile(
            "whole_map",
            "The whole atlas",
            "Every kind of thing in your atlas.",
            *(t for t in NodeType if t not in DERIVED_TYPES and t is not NodeType.UNSORTED),
        ),
    )
}  # fmt: skip


@dataclass(frozen=True)
class Options:
    # Both are off unless the owner chooses otherwise.
    include_quotes: bool = False
    include_people: bool = False
    # What is known only from notes and recordings around a journey. Off by default;
    # no screen offers it yet.
    include_journeys: bool = False

    @classmethod
    def of(cls, stored: dict[str, Any]) -> "Options":
        return cls(
            include_quotes=stored.get("include_quotes") is True,
            include_people=stored.get("include_people") is True,
            include_journeys=stored.get("include_journeys") is True,
        )


@dataclass
class Document:
    profile: str
    name: str
    options: Options
    generated_on: datetime.date
    concepts: list[dict[str, Any]] = field(default_factory=list)
    relationships: list[dict[str, Any]] = field(default_factory=list)
    # How much the choices kept out. Counts only.
    left_out: dict[str, int] = field(default_factory=dict)

    def counts(self) -> dict[str, Any]:
        return {
            "concepts": len(self.concepts),
            "relationships": len(self.relationships),
            "quotes": sum(len(concept.get("quotes", ())) for concept in self.concepts),
            "left_out": self.left_out,
        }

    def as_json(self) -> dict[str, Any]:
        return {
            "profile": self.profile,
            "name": self.name,
            "options": asdict(self.options),
            "generated_on": self.generated_on.isoformat(),
            "vocabulary_version": VOCABULARY_VERSION,
            "concepts": self.concepts,
            "relationships": self.relationships,
            "left_out": self.left_out,
        }


def _names_someone(names: set[str]) -> re.Pattern[str] | None:
    """Matches a text that names one of these people as a whole word, whatever its case."""
    usable = sorted((re.escape(name) for name in names if len(name) >= 2), key=len, reverse=True)
    if not usable:
        return None
    return re.compile(rf"(?<!\w)(?:{'|'.join(usable)})(?!\w)", re.IGNORECASE)


def build(session: Session, profile: Profile, options: Options, today: datetime.date) -> Document:
    """The part of the atlas a profile names, read through the ordinary live reads."""
    document = Document(profile.key, profile.name, options, today)
    areas = {area.id: area.name for area in session.scalars(select(LifeArea))}
    active = Node.state == RecordState.ACTIVE.value

    # Who the other people are: every person and group but the owner's own self.
    people = session.scalars(select(Node).where(active, Node.type.in_(PEOPLE))).all()
    others = [node for node in people if not node.attributes.get("is_self")]
    selves = {node.id for node in people if node.attributes.get("is_self")}
    other_ids = [node.id for node in others]
    called = {node.name for node in others} | set(
        session.scalars(select(NodeAlias.alias).where(NodeAlias.node_id.in_(other_ids)))
    )
    naming = None if options.include_people else _names_someone(called)

    wanted = profile.types if options.include_people else profile.types - PEOPLE
    found = session.scalars(
        select(Node).where(active, Node.type.in_(wanted)).order_by(Node.type, Node.name, Node.id)
    ).all()
    kept: dict[uuid.UUID, Node] = {}
    unnamed = 0
    for node in found:
        if node.id in selves:
            continue
        if naming and naming.search(f"{node.name}\n{node.description or ''}"):
            unnamed += 1
            continue
        kept[node.id] = node
    if not options.include_people:
        document.left_out["people"] = len(others) if profile.types & PEOPLE else 0
        document.left_out["concepts_naming_people"] = unnamed

    # What came from a journey: its sources, and what is known from them alone.
    journey_sources: set[uuid.UUID] = set()
    if not options.include_journeys:
        journey_sources = {
            source_id
            for source_id, metadata in session.execute(select(Source.id, Source.metadata_))
            if isinstance(metadata, dict) and metadata.get(JOURNEY_MARK) is True
        }
    only_journey: set[tuple[str, uuid.UUID]] = set()
    if journey_sources:
        behind: dict[tuple[str, uuid.UUID], set[bool]] = {}
        for target_kind, target_id, source_id in session.execute(
            select(Evidence.target_kind, Evidence.target_id, Statement.source_id).join(
                Statement, Statement.id == Evidence.statement_id
            )
        ):
            behind.setdefault((target_kind, target_id), set()).add(source_id in journey_sources)
        only_journey = {target for target, kinds in behind.items() if kinds == {True}}
        from_journeys = [node_id for node_id in kept if ("node", node_id) in only_journey]
        for node_id in from_journeys:
            del kept[node_id]
        document.left_out["from_journeys"] = len(from_journeys)
    elif not options.include_journeys:
        document.left_out["from_journeys"] = 0

    quotes: dict[uuid.UUID, list[dict[str, Any]]] = {}
    if options.include_quotes and kept:
        hidden = 0
        said = session.execute(
            select(Evidence.target_id, Evidence.stance, Statement)
            .join(Statement, Statement.id == Evidence.statement_id)
            .where(Evidence.target_kind == "node", Evidence.target_id.in_(kept))
            .order_by(Statement.said_at, Statement.id)
        )
        for target_id, stance, statement in said:
            if statement.source_id in journey_sources:
                continue
            if naming and naming.search(statement.quote):
                hidden += 1
                continue
            quotes.setdefault(target_id, []).append(
                {
                    "quote": statement.quote,
                    "said_by": statement.speaker_role,
                    "said_on": statement.said_at.date().isoformat(),
                    "stance": stance,
                }
            )
        if not options.include_people:
            document.left_out["quotes_naming_people"] = hidden

    for node in kept.values():
        concept: dict[str, Any] = {
            "id": str(node.id),
            "type": node.type,
            "kind": node.kind,
            "name": node.name,
            "description": node.description,
            "life_area": areas.get(node.life_area_id) if node.life_area_id else None,
            # How it is known. A hypothesis always carries its label (rule 11).
            "status": node.status,
            "noticed_by": sorted(node.noticed_by),
        }
        if options.include_quotes:
            concept["quotes"] = quotes.get(node.id, [])
        document.concepts.append(concept)

    edges = session.scalars(
        select(Edge)
        .where(
            Edge.state == RecordState.ACTIVE.value,
            Edge.from_node_id.in_(kept),
            Edge.to_node_id.in_(kept),
        )
        .order_by(Edge.type, Edge.id)
    )
    for edge in edges:
        if ("edge", edge.id) in only_journey:
            continue
        document.relationships.append(
            {
                "type": edge.type,
                "from": str(edge.from_node_id),
                "to": str(edge.to_node_id),
                "status": edge.status,
            }
        )
    return document


def render(document: Document) -> str:
    """The document as Markdown. Every item says how it is known."""
    options = document.options
    lines = [
        f"# {document.name}",
        "",
        f"From my Mental Atlas, written on {document.generated_on.isoformat()}.",
        ("With quotes." if options.include_quotes else "No quotes.")
        + (" With other people." if options.include_people else " No other people.")
        + ("" if options.include_journeys else " Nothing known only from a journey."),
        "",
        "Each item says how it is known:",
        *(f"- {words}" for words in STATUS_WORDS.values()),
    ]
    names = {concept["id"]: concept["name"] for concept in document.concepts}
    by_type: dict[str, list[dict[str, Any]]] = {}
    for concept in document.concepts:
        by_type.setdefault(concept["type"], []).append(concept)
    for kind, heading in TYPE_HEADINGS.items():
        if kind not in by_type:
            continue
        lines += ["", f"## {heading}", ""]
        for concept in by_type[kind]:
            where = f", {concept['life_area']}" if concept["life_area"] else ""
            lines.append(f"- **{concept['name']}** ({concept['status']}{where})")
            if concept["description"]:
                lines.append(f"  {concept['description']}")
            for quote in concept.get("quotes", ()):
                who = SPEAKERS.get(quote["said_by"], quote["said_by"])
                lines.append(f"  > “{quote['quote']}” ({who}, {quote['said_on']})")
    if document.relationships:
        lines += ["", "## How they connect", ""]
        for link in document.relationships:
            words = link["type"].replace("_", " ").lower()
            lines.append(f"- {names[link['from']]} {words} {names[link['to']]} ({link['status']})")
    if not document.concepts:
        lines += ["", "Nothing in the atlas fits this profile yet."]
    return "\n".join(lines) + "\n"


def write(
    session: Session, profile_key: str, stored_options: dict[str, Any], path: Path
) -> dict[str, Any]:
    """Write the curated archive to `path`. Returns counts for the log."""
    profile = PROFILES[profile_key]
    options = Options.of(stored_options)
    now = datetime.datetime.now(datetime.UTC)
    document = build(session, profile, options, now.date())
    manifest = {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "kind": "curated",
        "profile": profile.key,
        "options": asdict(options),
        "exported_at": now.isoformat(),
        "vocabulary_version": VOCABULARY_VERSION,
        "counts": document.counts(),
    }
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(MANIFEST, json.dumps(manifest, indent=2) + "\n")
        archive.writestr(
            PROFILE_JSON, json.dumps(document.as_json(), indent=2, ensure_ascii=False) + "\n"
        )
        archive.writestr(PROFILE_MD, render(document))
    return document.counts()
