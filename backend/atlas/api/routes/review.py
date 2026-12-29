"""Review before commit: the queue, the window for one source, decisions and commit.

Decisions are stored by the API: they are the owner's choices about a proposal, not
atlas rows. Commit only queues the commit stage; the worker stays the only writer to
the atlas (plan v2 sections 5 and 6A).
"""

import datetime
import uuid
from dataclasses import dataclass
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.api.deps import DbDep
from atlas.api.errors import ApiError
from atlas.api.routes.sources import SourceOut, _out
from atlas.db.models import Edge, ItemEdit, Node, ReviewDecision, ReviewNote, Run, Source
from atlas.domain import rules
from atlas.domain.generated.vocabulary import (
    ENDPOINTS,
    EvidenceBasis,
    EvidenceStance,
    LifeArea,
    NodeType,
    RelationshipType,
    SourceKind,
    SourceStatus,
    SpeakerRole,
    StatementKind,
    Status,
)
from atlas.domain.rules import EvidenceFact
from atlas.graph.store import name_on_atlas
from atlas.logging import get_logger
from atlas.pipeline.commit import proposal_runs
from atlas.pipeline.review import (
    existing_node,
    resume_after_review,
    rulings,
    segment_starts,
    unmatched_decisions,
)
from atlas.review import feedback
from atlas.review.changes import ChangeAction, value_now
from atlas.review.items import (
    REGROUPING,
    ItemKind,
    Reason,
    Verdict,
    apply_rulings,
    change_key,
    edge_key,
    folded_in,
    folded_key,
    is_reviewed,
    proposed_items,
    staying,
)
from atlas.review.quality import Tally, quality
from atlas.review.validate import (
    EdgeEnd,
    EditRefused,
    clean_edge_edit,
    clean_node_edit,
    clean_statement_edit,
)

router = APIRouter(tags=["review"])
log = get_logger("atlas.api.review")


# --- Response models ----------------------------------------------------------


class ReviewDecisionOut(BaseModel):
    verdict: Verdict
    reason: Reason | None
    edited: dict[str, Any] | None
    as_new: bool
    # Pre-filled from a decision made before the source was reprocessed.
    carried: bool
    decided_at: datetime.datetime


class ReviewQuoteOut(BaseModel):
    statement_key: str
    quote: str
    speaker_role: SpeakerRole
    stance: EvidenceStance
    basis: EvidenceBasis
    # The owner said these words do not belong to this rune.
    left_out: bool = False


class ReviewFoldedOut(BaseModel):
    """Something else that was said, which the pipeline took to be the same rune."""

    key: str
    type: NodeType
    name: str
    statement_keys: list[str]
    # The owner said it is a rune of its own.
    made_own: bool


class ReviewEndOut(BaseModel):
    key: str | None  # The concept's item key, or null when it is not up for review.
    node_id: str
    type: NodeType
    name: str


class ReviewRelationshipEndsOut(BaseModel):
    type: RelationshipType
    from_name: str
    to_name: str


class ReviewSaidOut(BaseModel):
    """The words a proposed change rests on."""

    statement_key: str
    quote: str
    speaker_role: SpeakerRole


class ReviewConceptOut(BaseModel):
    key: str
    node_id: str
    type: NodeType
    name: str
    description: str
    kind: str | None
    attributes: dict[str, Any]
    aliases: list[str]
    life_area: LifeArea
    status: Status
    # Plain-language label. A hypothesis always carries one (the hypothesis rule).
    status_line: str
    is_hypothesis: bool
    is_new: bool
    # The concept already in the atlas that this one joins, when it is not new.
    joins: ReviewEndOut | None
    quotes: list[ReviewQuoteOut]
    folded: list[ReviewFoldedOut]
    # Relationships that need this concept: rejecting it rejects them too.
    needed_by: list[str]
    decision: ReviewDecisionOut | None
    note: str | None
    # Set when the owner deleted a concept with this type and name before.
    removed_on: datetime.datetime | None


class ReviewRelationshipOut(BaseModel):
    key: str
    type: RelationshipType
    from_end: ReviewEndOut
    to_end: ReviewEndOut
    context: ReviewEndOut | None
    valid_from: str | None
    valid_to: str | None
    attributes: dict[str, Any]
    status: Status
    status_line: str
    is_hypothesis: bool
    quotes: list[ReviewQuoteOut]
    decision: ReviewDecisionOut | None
    note: str | None


class ReviewStatementOut(BaseModel):
    key: str
    quote: str
    speaker_role: SpeakerRole
    text: str
    kind: StatementKind
    about_time_text: str | None
    about_from: str | None
    about_to: str | None
    # Concepts and relationships this statement is evidence for.
    evidence_for: list[str]
    decision: ReviewDecisionOut | None
    note: str | None


class ReviewChangeOut(BaseModel):
    """A change to something already in the atlas. It is made only when approved."""

    key: str
    action: ChangeAction
    # What would change: a concept, or a relationship and its two ends.
    concept: ReviewEndOut | None
    relationship: ReviewRelationshipEndsOut | None
    # The value now and the value proposed. For a merge, `after` is the other concept's name.
    before: str | None
    after: str | None
    # What in the source suggests it, in the model's words.
    why: str
    quotes: list[ReviewSaidOut]
    decision: ReviewDecisionOut | None
    note: str | None


class ReviewUnmatchedOut(BaseModel):
    item_kind: ItemKind
    label: str
    verdict: Verdict
    reason: Reason | None
    decided_at: datetime.datetime


class ReviewWindow(BaseModel):
    source: SourceOut
    run_id: uuid.UUID
    concepts: list[ReviewConceptOut]
    unsorted: list[ReviewConceptOut]
    relationships: list[ReviewRelationshipOut]
    statements: list[ReviewStatementOut]
    changes: list[ReviewChangeOut]
    unmatched: list[ReviewUnmatchedOut]
    # Over what there is to decide on. Statements are not among it: approving a rune
    # approves the words behind it (D-188).
    total: int
    decided: int
    can_commit: bool


class ReviewQueueItem(BaseModel):
    source_id: uuid.UUID
    title: str
    kind: SourceKind
    occurred_at: datetime.datetime
    total: int
    decided: int


class ReviewDecisionIn(BaseModel):
    verdict: Verdict
    reason: Reason | None = None
    edited: dict[str, Any] | None = None
    # For a concept that joins an existing one: the owner says it is a new concept.
    as_new: bool = False
    # The owner has seen which relationships this edit removes, and agrees.
    confirm: bool = False


class ReviewNoteIn(BaseModel):
    """The owner's words on one finding. Empty takes the note away."""

    key: str
    text: str = Field(max_length=feedback.MAX_NOTE_CHARS)


class MissedIn(BaseModel):
    """Something that should have been found: what kind of thing, and what."""

    about: str
    text: str = Field(max_length=feedback.MAX_NOTE_CHARS)


class MissedOut(BaseModel):
    id: uuid.UUID
    about: str
    text: str


class FeedbackReport(BaseModel):
    markdown: str


class ReviewBulkIn(BaseModel):
    # "all" is every new item. A change to what is already there is approved on its own
    # or under its own heading, never by a button meant for the rest.
    group: Literal["all", "concepts", "unsorted", "relationships", "statements", "changes"] = "all"
    # With group "concepts": only this type's heading.
    node_type: NodeType | None = None
    # Only these items of the group: what is on the page the owner has just read (D-169).
    keys: list[str] | None = Field(default=None, max_length=100)


# --- Building the window --------------------------------------------------------


@dataclass
class Loaded:
    """One source's proposal and the owner's decisions on it."""

    source: Source
    run: Run
    drafts: list[dict[str, Any]]
    proposal: dict[str, Any]
    fingerprints: dict[tuple[ItemKind, str], str]
    decisions: dict[tuple[ItemKind, str], ReviewDecision]
    notes: dict[tuple[str, str], ReviewNote]

    def note(self, kind: ItemKind, key: str) -> str | None:
        note = self.notes.get((kind.value, self.fingerprints.get((kind, key), "")))
        return note.text if note else None

    @property
    def to_decide(self) -> list[tuple[ItemKind, str]]:
        """What the owner goes through. Statements can be looked at, and need not be."""
        return [k for k in self.fingerprints if k[0] is not ItemKind.STATEMENT]

    @property
    def can_commit(self) -> bool:
        """Every rune and every suggested change is decided. A connection or a statement
        left alone is written as it was proposed: the commit is the owner's yes to it."""
        waits = (ItemKind.NODE, ItemKind.CHANGE)
        return all(k in self.decisions for k in self.fingerprints if k[0] in waits)


def api_key(kind: ItemKind, key: str) -> str:
    return f"{kind.value}:{key}"


def parse_key(value: str) -> tuple[ItemKind, str]:
    kind, _, key = value.partition(":")
    try:
        return ItemKind(kind), key
    except ValueError as error:
        raise ApiError(404, "item_not_found", "No such item in this review.") from error


def _source(db: Session, source_id: uuid.UUID) -> Source:
    source = db.get(Source, source_id)
    if source is None:
        raise ApiError(404, "source_not_found", "No such source.")
    return source


def load(db: Session, source: Source) -> Loaded:
    if source.status != SourceStatus.NEEDS_REVIEW.value:
        raise ApiError(409, "not_in_review", "This source is not waiting for review.")
    _, run, drafts = proposal_runs(db, source)
    assert run.raw_output is not None
    proposal = run.raw_output["proposal"]
    items = proposed_items(source.id, drafts, proposal, segment_starts(db, source.id))
    decisions = {
        (ItemKind(d.item_kind), d.item_key): d
        for d in db.scalars(select(ReviewDecision).where(ReviewDecision.run_id == run.id))
    }
    return Loaded(
        source,
        run,
        drafts,
        proposal,
        {(i.kind, i.key): i.fingerprint for i in items},
        decisions,
        feedback.notes_on(db, source.id),
    )


def _decision(d: ReviewDecision | None) -> ReviewDecisionOut | None:
    if d is None:
        return None
    return ReviewDecisionOut(
        verdict=Verdict(d.verdict),
        reason=Reason(d.reason) if d.reason else None,
        edited=d.edited_payload,
        as_new=d.as_new,
        carried=d.carried_from is not None,
        decided_at=d.decided_at,
    )


def _facts(
    links: list[dict[str, Any]], drafts: dict[str, dict[str, Any]], when: datetime.datetime
) -> list[EvidenceFact]:
    return [
        EvidenceFact(
            speaker_role=SpeakerRole(drafts[link["statement_id"]]["speaker_role"]),
            basis=EvidenceBasis(link["basis"]),
            stance=EvidenceStance(link["stance"]),
            said_at=when,
            confidence=link.get("confidence"),
            life_area_weights=link.get("life_area_weights"),
        )
        for link in links
        if link["statement_id"] in drafts
    ]


def _quotes(links: list[dict[str, Any]], drafts: dict[str, dict[str, Any]]) -> list[ReviewQuoteOut]:
    return [
        ReviewQuoteOut(
            statement_key=api_key(ItemKind.STATEMENT, link["statement_id"]),
            quote=drafts[link["statement_id"]]["quote"],
            speaker_role=SpeakerRole(drafts[link["statement_id"]]["speaker_role"]),
            stance=EvidenceStance(link["stance"]),
            basis=EvidenceBasis(link["basis"]),
        )
        for link in links
        if link["statement_id"] in drafts
    ]


def _removed(db: Session, fingerprints: set[str]) -> dict[str, datetime.datetime]:
    """When the owner last deleted a concept with each fingerprint, if it is still deleted."""
    last: dict[str, ItemEdit] = {}
    for edit in db.scalars(
        select(ItemEdit)
        .where(
            ItemEdit.fingerprint.in_(fingerprints),
            ItemEdit.action.in_(["delete", "restore"]),
            ItemEdit.target_kind == ItemKind.NODE.value,
        )
        .order_by(ItemEdit.edited_at, ItemEdit.id)
    ):
        last[edit.fingerprint] = edit
    return {fp: e.edited_at for fp, e in last.items() if e.action == "delete"}


def _effective_node(node: dict[str, Any], decision: ReviewDecision | None) -> dict[str, Any]:
    """A node as it will be written: with the owner's edits, if any."""
    if decision is None or decision.verdict != Verdict.EDITED.value or not decision.edited_payload:
        return node
    edited = {**node, **{k: v for k, v in decision.edited_payload.items() if k != "aliases"}}
    if "aliases" in decision.edited_payload:
        edited["names"] = decision.edited_payload["aliases"]
    return edited


def _regrouped(decision: ReviewDecision | None) -> dict[str, list[str]]:
    """What the owner took out of a rune, if anything."""
    payload = (decision.edited_payload if decision else None) or {}
    return {name: list(payload[name]) for name in REGROUPING if payload.get(name)}


def window(db: Session, loaded: Loaded) -> ReviewWindow:
    source, drafts_list, proposal = loaded.source, loaded.drafts, loaded.proposal
    drafts = {d["id"]: d for d in drafts_list}
    nodes = {n["node_id"]: n for n in proposal["nodes"]}
    node_decisions = {k: d for (kind, k), d in loaded.decisions.items() if kind is ItemKind.NODE}

    def end(node_id: str) -> ReviewEndOut:
        node = _effective_node(nodes[node_id], node_decisions.get(node_id))
        reviewed = is_reviewed(nodes[node_id])
        return ReviewEndOut(
            key=api_key(ItemKind.NODE, node_id) if reviewed else None,
            node_id=node_id,
            type=NodeType(node["type"]),
            name=node["name"],
        )

    needed_by: dict[str, list[str]] = {}
    evidence_for: dict[str, list[str]] = {}
    relationships = []
    for edge in proposal["edges"]:
        key = edge_key(edge)
        item = api_key(ItemKind.EDGE, key)
        for node_id in (edge["from_node_id"], edge["to_node_id"]):
            needed_by.setdefault(node_id, []).append(item)
        for link in edge["evidence"]:
            evidence_for.setdefault(link["statement_id"], []).append(item)
        decided = loaded.decisions.get((ItemKind.EDGE, key))
        shown = {**edge, **(decided.edited_payload or {})} if decided else edge
        status = rules.compute(_facts(edge["evidence"], drafts, source.occurred_at)).status
        relationships.append(
            ReviewRelationshipOut(
                key=item,
                type=RelationshipType(shown["type"]),
                from_end=end(shown["from_node_id"]),
                to_end=end(shown["to_node_id"]),
                context=end(shown["context_event_id"])
                if shown.get("context_event_id") in nodes
                else None,
                valid_from=shown.get("valid_from"),
                valid_to=shown.get("valid_to"),
                attributes=shown.get("attributes") or {},
                status=status,
                status_line=rules.status_line(status),
                is_hypothesis=status is Status.HYPOTHESIS,
                quotes=_quotes(edge["evidence"], drafts),
                decision=_decision(decided),
                note=loaded.note(ItemKind.EDGE, key),
            )
        )

    removed = _removed(
        db,
        {fp for (kind, _), fp in loaded.fingerprints.items() if kind is ItemKind.NODE},
    )
    concepts: list[ReviewConceptOut] = []
    unsorted: list[ReviewConceptOut] = []
    for node_id, original in nodes.items():
        if not is_reviewed(original):
            continue
        for link in original["evidence"]:
            evidence_for.setdefault(link["statement_id"], []).append(
                api_key(ItemKind.NODE, node_id)
            )
        decided = node_decisions.get(node_id)
        node = _effective_node(original, decided)
        regrouped = _regrouped(decided)
        stay = staying(original, regrouped)
        computed = rules.compute(_facts(stay, drafts, source.occurred_at))
        own = set(regrouped.get("made_own", []))
        quotes = _quotes(original["evidence"], drafts)
        for quote in quotes:
            quote.left_out = parse_key(quote.statement_key)[1] in regrouped.get("left_out", [])
        joins = None
        if not original["is_new"]:
            row = db.get(Node, uuid.UUID(node_id))
            joins = ReviewEndOut(
                key=None,
                node_id=node_id,
                type=NodeType(row.type if row else original["type"]),
                name=name_on_atlas(db, row) if row else original["name"],
            )
        out = ReviewConceptOut(
            key=api_key(ItemKind.NODE, node_id),
            node_id=node_id,
            type=NodeType(node["type"]),
            name=node["name"],
            description=node.get("description") or "",
            kind=node.get("kind"),
            attributes=node.get("attributes") or {},
            aliases=[n for n in node.get("names", []) if n != node["name"]],
            life_area=LifeArea(node.get("life_area") or computed.home_area.value),
            status=computed.status,
            status_line=rules.status_line(computed.status),
            is_hypothesis=computed.status is Status.HYPOTHESIS,
            is_new=original["is_new"],
            joins=joins,
            quotes=quotes,
            folded=[
                ReviewFoldedOut(
                    key=folded_key(folded),
                    type=NodeType(folded["type"]),
                    name=folded["name"],
                    statement_keys=[
                        api_key(ItemKind.STATEMENT, statement_id)
                        for statement_id in folded["statement_ids"]
                        if statement_id in drafts
                    ],
                    made_own=folded_key(folded) in own,
                )
                for folded in folded_in(original)
            ],
            needed_by=needed_by.get(node_id, []),
            decision=_decision(decided),
            note=loaded.note(ItemKind.NODE, node_id),
            removed_on=removed.get(loaded.fingerprints[(ItemKind.NODE, node_id)]),
        )
        (unsorted if node["type"] == NodeType.UNSORTED.value else concepts).append(out)

    statements = []
    for draft in drafts_list:
        decided = loaded.decisions.get((ItemKind.STATEMENT, draft["id"]))
        shown = {**draft, **(decided.edited_payload or {})} if decided else draft
        statements.append(
            ReviewStatementOut(
                key=api_key(ItemKind.STATEMENT, draft["id"]),
                quote=draft["quote"],
                speaker_role=SpeakerRole(draft["speaker_role"]),
                text=shown["text"],
                kind=StatementKind(shown["kind"]),
                about_time_text=shown.get("about_time_text"),
                about_from=shown.get("about_from"),
                about_to=shown.get("about_to"),
                evidence_for=evidence_for.get(draft["id"], []),
                decision=_decision(decided),
                note=loaded.note(ItemKind.STATEMENT, draft["id"]),
            )
        )

    concepts.sort(key=lambda c: (c.type.value, c.name.casefold()))
    return ReviewWindow(
        source=_out(db, source),
        run_id=loaded.run.id,
        concepts=concepts,
        unsorted=unsorted,
        relationships=relationships,
        statements=statements,
        changes=[_change(db, loaded, change) for change in proposal.get("changes", [])],
        unmatched=[_unmatched(db, d) for d in unmatched_decisions(db, source, loaded.run)],
        total=len(loaded.to_decide),
        decided=sum(1 for k in loaded.to_decide if k in loaded.decisions),
        can_commit=loaded.can_commit,
    )


def _change(db: Session, loaded: Loaded, change: dict[str, Any]) -> ReviewChangeOut:
    """A proposed change in the terms the owner sees: what it is, and what it would become.
    What they have deleted since is not named (rule 19); such a change is left out later."""
    action, target_id = ChangeAction(change["action"]), uuid.UUID(change["target_id"])
    concept = relationship = before = None
    after: str | None = change["to"] or None
    if action is ChangeAction.END:
        edge = db.scalars(select(Edge).where(Edge.id == target_id)).one_or_none()
        if edge is not None:
            relationship = ReviewRelationshipEndsOut(
                type=RelationshipType(edge.type),
                from_name=_name(db, edge.from_node_id),
                to_name=_name(db, edge.to_node_id),
            )
    else:
        node = db.scalars(select(Node).where(Node.id == target_id)).one_or_none()
        if node is not None:
            concept = ReviewEndOut(
                key=None, node_id=str(node.id), type=NodeType(node.type), name=node.name
            )
            before = value_now(db, node, action)
        if action is ChangeAction.MERGE:
            after = _name(db, uuid.UUID(change["to"]))
    drafts = {d["id"]: d for d in loaded.drafts}
    key = change_key(change)
    return ReviewChangeOut(
        key=api_key(ItemKind.CHANGE, key),
        action=action,
        concept=concept,
        relationship=relationship,
        before=before,
        after=after,
        why=change["why"],
        quotes=[
            ReviewSaidOut(
                statement_key=api_key(ItemKind.STATEMENT, statement_id),
                quote=drafts[statement_id]["quote"],
                speaker_role=SpeakerRole(drafts[statement_id]["speaker_role"]),
            )
            for statement_id in change["statement_ids"]
            if statement_id in drafts
        ],
        decision=_decision(loaded.decisions.get((ItemKind.CHANGE, key))),
        note=loaded.note(ItemKind.CHANGE, key),
    )


def _name(db: Session, node_id: uuid.UUID) -> str:
    node = db.scalar(select(Node).where(Node.id == node_id))
    return name_on_atlas(db, node) if node else "something no longer in your atlas"


def _unmatched(db: Session, decision: ReviewDecision) -> ReviewUnmatchedOut:
    """Name an old decision from the run it was made on, which is kept after a reprocess."""
    run = db.get(Run, decision.run_id)
    output = (run.raw_output if run else None) or {}
    label = "An item from an earlier extraction"
    if decision.item_kind == ItemKind.NODE.value:
        for node in output.get("proposal", {}).get("nodes", []):
            if node["node_id"] == decision.item_key:
                label = node["name"]
    elif decision.item_kind == ItemKind.EDGE.value:
        label = decision.item_key.split("|")[0].replace("_", " ").lower()
    elif decision.item_kind == ItemKind.CHANGE.value:
        label = "A suggested change"
    else:
        for draft in output.get("statements", []):
            if draft["id"] == decision.item_key:
                label = draft["quote"]
    return ReviewUnmatchedOut(
        item_kind=ItemKind(decision.item_kind),
        label=label,
        verdict=Verdict(decision.verdict),
        reason=Reason(decision.reason) if decision.reason else None,
        decided_at=decision.decided_at,
    )


# --- Writing decisions ------------------------------------------------------------


def _store(
    db: Session,
    loaded: Loaded,
    kind: ItemKind,
    key: str,
    verdict: Verdict,
    *,
    reason: Reason | None = None,
    edited: dict[str, Any] | None = None,
    as_new: bool = False,
) -> None:
    decision = loaded.decisions.get((kind, key))
    if decision is None:
        decision = ReviewDecision(
            user_id=loaded.source.user_id,
            source_id=loaded.source.id,
            run_id=loaded.run.id,
            item_kind=kind.value,
            item_key=key,
            fingerprint=loaded.fingerprints[(kind, key)],
        )
        db.add(decision)
        loaded.decisions[(kind, key)] = decision
    decision.verdict = verdict.value
    decision.reason = reason.value if reason else None
    # A rejected rune keeps only what was made a rune of its own out of it.
    made_own = {k: v for k, v in (edited or {}).items() if k == "made_own" and v}
    decision.edited_payload = edited if verdict is Verdict.EDITED else (made_own or None)
    decision.as_new = as_new
    decision.carried_from = None
    decision.decided_at = datetime.datetime.now(datetime.UTC)


def _earlier_edit(loaded: Loaded, kind: ItemKind, key: str) -> dict[str, Any]:
    """What the owner already changed on this item. A later edit adds to it."""
    decision = loaded.decisions.get((kind, key))
    if decision is None or decision.verdict != Verdict.EDITED.value:
        return {}
    return dict(decision.edited_payload or {})


def _effective_edge(loaded: Loaded, edge: dict[str, Any]) -> dict[str, Any]:
    """A relationship as it will be written: with the owner's edits, if any."""
    return {**edge, **_earlier_edit(loaded, ItemKind.EDGE, edge_key(edge))}


def _node_type(loaded: Loaded, node_id: str) -> str:
    node = next(n for n in loaded.proposal["nodes"] if n["node_id"] == node_id)
    return str(_effective_node(node, loaded.decisions.get((ItemKind.NODE, node_id)))["type"])


def _approve_words(
    db: Session, loaded: Loaded, node: dict[str, Any], regrouped: dict[str, list[str]]
) -> None:
    """Approving a rune approves the words behind it (D-188). An answer already given on
    them stands, and words left out of this rune are not answered for."""
    for link in node["evidence"]:
        item = (ItemKind.STATEMENT, link["statement_id"])
        if item[1] in regrouped.get("left_out", []):
            continue
        if item in loaded.fingerprints and item not in loaded.decisions:
            _store(db, loaded, *item, Verdict.APPROVED)


def _clean_regrouping(node: dict[str, Any], edited: dict[str, Any]) -> dict[str, list[str]]:
    """The owner's word on what does not belong to a rune, checked against what it holds."""
    known = {
        "left_out": {link["statement_id"] for link in node["evidence"]},
        "made_own": {folded_key(folded) for folded in folded_in(node)},
    }
    out: dict[str, list[str]] = {}
    for name in REGROUPING:
        if name not in edited:
            continue
        given = edited[name]
        if not isinstance(given, list) or any(
            not isinstance(one, str) or one not in known[name] for one in given
        ):
            raise ApiError(422, "not_in_this_rune", "That is not part of this rune.")
        out[name] = list(dict.fromkeys(given))
    return out


def _decide_node(db: Session, loaded: Loaded, key: str, body: ReviewDecisionIn) -> None:
    node = next(n for n in loaded.proposal["nodes"] if n["node_id"] == key)
    regrouped = _regrouped(loaded.decisions.get((ItemKind.NODE, key)))
    if body.verdict is Verdict.EDITED:
        regrouped |= _clean_regrouping(node, body.edited or {})
        regrouped = {name: given for name, given in regrouped.items() if given}
        if regrouped and not staying(node, regrouped):
            raise ApiError(
                422,
                "nothing_left",
                "That would leave this rune with no words behind it. Reject it instead.",
            )
    if body.as_new and node["is_new"]:
        raise ApiError(422, "already_new", "This concept is already new.")
    edited = None
    own_fields = {k: v for k, v in (body.edited or {}).items() if k not in REGROUPING}
    if body.verdict is Verdict.EDITED and own_fields:
        if not node["is_new"] and not body.as_new:
            raise ApiError(
                409,
                "joined_concept_not_editable",
                "This joins a concept already in the atlas. Accept it, split it off as new, "
                "or edit the concept in the atlas after commit.",
            )
        base = {**node, **existing_node(db, key)} if body.as_new else node
        earlier = _earlier_edit(loaded, ItemKind.NODE, key)
        base = {**base, **{k: v for k, v in earlier.items() if k != "aliases"}}
        drafts = {d["id"]: d for d in loaded.drafts}
        rejected = {
            k
            for (kind, k), d in loaded.decisions.items()
            if kind is ItemKind.STATEMENT and d.verdict == Verdict.REJECTED.value
        }
        live = [link for link in staying(node, regrouped) if link["statement_id"] not in rejected]
        # Each relationship with the ends the owner gave it, not the ones first proposed.
        shown = [(edge_key(e), _effective_edge(loaded, e)) for e in loaded.proposal["edges"]]
        ends = [
            EdgeEnd(
                key=api_key(ItemKind.EDGE, original),
                type=edge["type"],
                from_type=_node_type(loaded, edge["from_node_id"]),
                to_type=_node_type(loaded, edge["to_node_id"]),
                from_is_node=edge["from_node_id"] == key,
                context_is_node=edge.get("context_event_id") == key,
            )
            for original, edge in shown
            if key in (edge["from_node_id"], edge["to_node_id"], edge.get("context_event_id"))
        ]
        try:
            change = clean_node_edit(
                base,
                own_fields,
                _facts(live, drafts, loaded.source.occurred_at),
                ends,
                confirm=body.confirm,
            )
        except EditRefused as refused:
            raise ApiError(
                422, refused.code, refused.reason, keys=refused.keys or None
            ) from refused
        edited = {**earlier, **change.payload}
        for item in change.dropped_edges:
            _, edge = parse_key(item)
            _store(db, loaded, ItemKind.EDGE, edge, Verdict.REJECTED, reason=Reason.WRONG_TYPE)
    elif body.verdict is Verdict.EDITED:
        edited = _earlier_edit(loaded, ItemKind.NODE, key)
    verdict = body.verdict
    if verdict is Verdict.REJECTED:
        edited = {"made_own": regrouped["made_own"]} if regrouped.get("made_own") else None
    else:
        # What was taken out of a rune stays out of it, whatever else is decided later.
        edited = {k: v for k, v in (edited or {}).items() if k not in REGROUPING} | regrouped
        verdict = Verdict.EDITED if edited else Verdict.APPROVED
    _store(
        db,
        loaded,
        ItemKind.NODE,
        key,
        verdict,
        reason=body.reason,
        edited=edited,
        as_new=body.as_new,
    )
    if verdict is not Verdict.REJECTED:
        _approve_words(db, loaded, node, regrouped)
    else:
        # Rejecting a concept rejects the relationships that need it.
        for edge in loaded.proposal["edges"]:
            shown_edge = _effective_edge(loaded, edge)
            if key in (shown_edge["from_node_id"], shown_edge["to_node_id"]):
                _store(
                    db, loaded, ItemKind.EDGE, edge_key(edge), Verdict.REJECTED, reason=body.reason
                )


def _decide_edge(db: Session, loaded: Loaded, key: str, body: ReviewDecisionIn) -> None:
    if body.as_new:
        raise ApiError(422, "not_a_match", "Only a concept can be split off as new.")
    edited = None
    if body.verdict is Verdict.EDITED:
        edge = next(e for e in loaded.proposal["edges"] if edge_key(e) == key)
        types = {n["node_id"]: _node_type(loaded, n["node_id"]) for n in loaded.proposal["nodes"]}
        earlier = _earlier_edit(loaded, ItemKind.EDGE, key)
        try:
            edited = {**earlier, **clean_edge_edit({**edge, **earlier}, body.edited or {}, types)}
        except EditRefused as refused:
            raise ApiError(422, refused.code, refused.reason) from refused
    _store(db, loaded, ItemKind.EDGE, key, body.verdict, reason=body.reason, edited=edited)


def _decide_statement(db: Session, loaded: Loaded, key: str, body: ReviewDecisionIn) -> None:
    if body.as_new:
        raise ApiError(422, "not_a_match", "Only a concept can be split off as new.")
    edited = None
    if body.verdict is Verdict.EDITED:
        draft = next(d for d in loaded.drafts if d["id"] == key)
        earlier = _earlier_edit(loaded, ItemKind.STATEMENT, key)
        try:
            edited = {**earlier, **clean_statement_edit(body.edited or {}, {**draft, **earlier})}
        except EditRefused as refused:
            raise ApiError(422, refused.code, refused.reason) from refused
    _store(db, loaded, ItemKind.STATEMENT, key, body.verdict, reason=body.reason, edited=edited)


def _decide_change(db: Session, loaded: Loaded, key: str, body: ReviewDecisionIn) -> None:
    if body.as_new or body.verdict is Verdict.EDITED:
        raise ApiError(422, "change_not_editable", "A proposed change is approved or rejected.")
    _store(db, loaded, ItemKind.CHANGE, key, body.verdict, reason=body.reason)


# --- Quality counts -------------------------------------------------------------


class QualityCounts(BaseModel):
    approved: int
    edited: int
    rejected: int
    # After commit: edits, merges and splits; deletes; restores.
    changed_after: int
    deleted_after: int
    restored_after: int


class QualityGroup(QualityCounts):
    key: str


class QualitySource(QualityCounts):
    source_id: uuid.UUID
    title: str
    kind: SourceKind
    occurred_at: datetime.datetime


class QualityOutcome(BaseModel):
    """What became of the concepts found in one source."""

    source_id: uuid.UUID
    found: int
    joined: int
    new: int
    rejected: int


class QualityWeek(QualityCounts):
    week_of: datetime.date


class QualityReason(BaseModel):
    reason: Reason
    count: int


class QualityReport(BaseModel):
    total: QualityCounts
    by_item_kind: list[QualityGroup]
    by_concept_type: list[QualityGroup]
    # Changes proposed to what was already in the atlas, by what they would do.
    by_change: list[QualityGroup]
    by_source: list[QualitySource]
    # In the order of `by_source`. A source with no concept reviewed is left out.
    outcomes: list[QualityOutcome]
    by_week: list[QualityWeek]
    by_reason: list[QualityReason]


def _counts(tally: Tally) -> dict[str, int]:
    return dict(vars(tally))


@router.get("/review/quality")
def review_quality(db: DbDep) -> QualityReport:
    """Counts of verdicts, reasons and later changes, by type, source and week. Counts only."""
    report = quality(db)
    sources = sorted(report.sources.values(), key=lambda s: (s.occurred_at, s.id), reverse=True)
    return QualityReport(
        total=QualityCounts(**_counts(report.total)),
        by_item_kind=[
            QualityGroup(key=key, **_counts(t)) for key, t in sorted(report.by_item_kind.items())
        ],
        by_concept_type=[
            QualityGroup(key=key, **_counts(t)) for key, t in sorted(report.by_concept_type.items())
        ],
        by_change=[
            QualityGroup(key=key, **_counts(t)) for key, t in sorted(report.by_change.items())
        ],
        by_source=[
            QualitySource(
                source_id=s.id,
                title=s.title,
                kind=SourceKind(s.kind),
                occurred_at=s.occurred_at,
                **_counts(report.by_source[s.id]),
            )
            for s in sources
        ],
        outcomes=[
            QualityOutcome(source_id=s.id, **vars(report.outcomes[s.id]))
            for s in sources
            if s.id in report.outcomes
        ],
        by_week=[
            QualityWeek(week_of=week, **_counts(t)) for week, t in sorted(report.by_week.items())
        ],
        by_reason=[
            QualityReason(reason=Reason(reason), count=count)
            for reason, count in report.reasons.most_common()
        ],
    )


@router.get("/review/feedback")
def review_feedback(db: DbDep) -> FeedbackReport:
    """The report on the pipeline's work, for the owner to read and share if they choose.
    It names no source and holds no quote and no text of the atlas (D-179)."""
    return FeedbackReport(markdown=feedback.report(db))


@router.get("/review")
def review_queue(db: DbDep) -> list[ReviewQueueItem]:
    """Sources waiting for the owner's review, oldest first. One with nothing in it to
    decide, or nothing left since something was deleted, waits for nobody: it goes on by
    itself and is not listed (D-176)."""
    queue = []
    for source in db.scalars(
        select(Source)
        .where(Source.status == SourceStatus.NEEDS_REVIEW.value)
        .order_by(Source.occurred_at, Source.id)
    ):
        loaded = load(db, source)
        if not loaded.fingerprints:
            resume_after_review(db, source)
            log.info("review.nothing_to_decide", source_id=source.id)
            continue
        queue.append(
            ReviewQueueItem(
                source_id=source.id,
                title=source.title,
                kind=SourceKind(source.kind),
                occurred_at=source.occurred_at,
                total=len(loaded.to_decide),
                decided=sum(1 for k in loaded.to_decide if k in loaded.decisions),
            )
        )
    return queue


@router.get("/sources/{source_id}/review")
def get_review(source_id: uuid.UUID, db: DbDep) -> ReviewWindow:
    """Everything a source proposes, grouped, with the owner's decisions so far."""
    return window(db, load(db, _source(db, source_id)))


@router.put("/sources/{source_id}/review/items/{item_key:path}")
def decide_item(
    source_id: uuid.UUID, item_key: str, body: ReviewDecisionIn, db: DbDep
) -> ReviewWindow:
    """Approve, edit or reject one item. Returns the whole window, cascades applied."""
    loaded = load(db, _source(db, source_id))
    kind, key = parse_key(item_key)
    if (kind, key) not in loaded.fingerprints:
        raise ApiError(404, "item_not_found", "No such item in this review.")
    if body.verdict is Verdict.EDITED and not body.edited:
        raise ApiError(422, "nothing_edited", "An edit needs at least one changed field.")
    if kind is ItemKind.NODE:
        _decide_node(db, loaded, key, body)
    elif kind is ItemKind.EDGE:
        _decide_edge(db, loaded, key, body)
    elif kind is ItemKind.CHANGE:
        _decide_change(db, loaded, key, body)
    else:
        _decide_statement(db, loaded, key, body)
    db.flush()
    log.info("review.decided", source_id=source_id, item_kind=kind, verdict=body.verdict)
    return window(db, loaded)


@router.put("/sources/{source_id}/review/notes")
def note_item(source_id: uuid.UUID, body: ReviewNoteIn, db: DbDep) -> ReviewWindow:
    """Keep the owner's words on one finding. It decides nothing about it."""
    loaded = load(db, _source(db, source_id))
    kind, key = parse_key(body.key)
    if (kind, key) not in loaded.fingerprints:
        raise ApiError(404, "item_not_found", "No such item in this review.")
    if kind is ItemKind.NODE:
        about = next(str(n["type"]) for n in loaded.proposal["nodes"] if n["node_id"] == key)
    else:
        about = "statement" if kind is ItemKind.STATEMENT else key.partition("|")[0]
    feedback.write_note(db, loaded.source, kind, loaded.fingerprints[(kind, key)], about, body.text)
    loaded.notes = feedback.notes_on(db, source_id)
    log.info("review.noted", source_id=source_id, item_kind=kind)
    return window(db, loaded)


def _missed(db: Session, source_id: uuid.UUID) -> list[MissedOut]:
    return [
        MissedOut(id=note.id, about=note.about, text=note.text)
        for note in feedback.missed(db, source_id)
    ]


@router.get("/sources/{source_id}/review/missed")
def list_missed(source_id: uuid.UUID, db: DbDep) -> list[MissedOut]:
    """What the owner says was not found in this source, reviewed already or not."""
    return _missed(db, _source(db, source_id).id)


@router.post("/sources/{source_id}/review/missed")
def add_missed(source_id: uuid.UUID, body: MissedIn, db: DbDep) -> list[MissedOut]:
    source = _source(db, source_id)
    if body.about not in feedback.MISSED_ABOUT:
        raise ApiError(422, "unknown_kind", "Choose what kind of thing was missed.")
    if not body.text.strip():
        raise ApiError(422, "nothing_said", "Say what was missed.")
    db.add(
        ReviewNote(
            user_id=source.user_id, source_id=source.id, about=body.about, text=body.text.strip()
        )
    )
    db.flush()
    log.info("review.missed_noted", source_id=source_id)
    return _missed(db, source.id)


@router.delete("/sources/{source_id}/review/missed/{note_id}")
def remove_missed(source_id: uuid.UUID, note_id: uuid.UUID, db: DbDep) -> list[MissedOut]:
    source = _source(db, source_id)
    note = db.get(ReviewNote, note_id)
    if note is None or note.source_id != source.id or note.item_kind is not None:
        raise ApiError(404, "note_not_found", "No such note.")
    db.delete(note)
    db.flush()
    return _missed(db, source.id)


@router.post("/sources/{source_id}/review/bulk")
def bulk_approve(source_id: uuid.UUID, body: ReviewBulkIn, db: DbDep) -> ReviewWindow:
    """Approve every undecided item under one heading, or every new one left."""
    loaded = load(db, _source(db, source_id))
    nodes = {n["node_id"]: n for n in loaded.proposal["nodes"]}
    wanted = None if body.keys is None else set(body.keys)
    approved = 0
    for kind, key in loaded.fingerprints:
        if (kind, key) in loaded.decisions:
            continue
        if wanted is not None and api_key(kind, key) not in wanted:
            continue
        if (kind is ItemKind.CHANGE) != (body.group == "changes"):
            continue
        if body.group in ("concepts", "unsorted"):
            if kind is not ItemKind.NODE:
                continue
            is_unsorted = nodes[key]["type"] == NodeType.UNSORTED.value
            if is_unsorted != (body.group == "unsorted"):
                continue
            if body.node_type is not None and nodes[key]["type"] != body.node_type.value:
                continue
        elif (body.group == "relationships" and kind is not ItemKind.EDGE) or (
            body.group == "statements" and kind is not ItemKind.STATEMENT
        ):
            continue
        _store(db, loaded, kind, key, Verdict.APPROVED)
        if kind is ItemKind.NODE:
            _approve_words(db, loaded, nodes[key], {})
        approved += 1
    db.flush()
    log.info("review.bulk_approved", source_id=source_id, group=body.group, count=approved)
    return window(db, loaded)


@router.post("/sources/{source_id}/review/commit")
def commit_review(source_id: uuid.UUID, db: DbDep) -> SourceOut:
    """Once every rune and suggested change has a decision, queue the commit stage, which
    applies them. Connections and statements left alone go in as they were proposed."""
    loaded = load(db, _source(db, source_id))
    if not loaded.can_commit:
        raise ApiError(409, "review_incomplete", "Decide on every rune and suggested change first.")
    # The commit-time rules run again on the result, so a refusal comes back here, not later.
    applied = apply_rulings(
        loaded.drafts,
        loaded.proposal,
        rulings(db, loaded.run),
        lambda node_id: existing_node(db, node_id),
    )
    drafts = {d["id"]: d for d in applied.drafts}
    for node in applied.proposal["nodes"]:
        facts = _facts(node["evidence"], drafts, loaded.source.occurred_at)
        if (
            node["is_new"]
            and rules.is_diagnosis(node["type"], node["kind"])
            and not rules.diagnosis_allowed(facts)
        ):
            raise ApiError(
                409,
                "diagnosis_without_explicit_statement",
                "A diagnosis would be left without a statement that names it. Reject it too.",
                keys=[api_key(ItemKind.NODE, node["node_id"])],
            )
    # Edits made in any order must still leave every relationship between types it allows.
    types = {n["node_id"]: str(n["type"]) for n in applied.proposal["nodes"]}
    for edge in applied.proposal["edges"]:
        allowed_from, allowed_to = ENDPOINTS[RelationshipType(edge["type"])]
        context = edge.get("context_event_id")
        if (
            NodeType(types[edge["from_node_id"]]) not in allowed_from
            or NodeType(types[edge["to_node_id"]]) not in allowed_to
            or (context and types.get(context) != NodeType.EVENT.value)
        ):
            raise ApiError(
                409,
                "endpoints_not_allowed",
                "A relationship no longer fits the types of the concepts it joins. "
                "Change or reject it.",
            )
    resume_after_review(db, loaded.source)
    log.info("review.committed", source_id=source_id, rejected=sum(applied.rejected.values()))
    return _out(db, loaded.source, with_stages=True)
