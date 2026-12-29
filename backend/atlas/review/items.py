"""The items a source proposes, and the owner's decisions applied to them before commit.

A proposal is what the concepts stage (or a test-data import) keeps on its run:
statement drafts, nodes and edges matched against the atlas, and changes to what is
already there. The review window shows one item for each, and each gets a verdict.
Commit applies the verdicts here, then writes what is left exactly as it would have
without review. A change alone needs the owner's yes: with no verdict it is not made.
"""

import copy
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from atlas.db.ids import new_id
from atlas.domain.text import normalize_name
from atlas.review.fingerprints import (
    change_fingerprint,
    edge_fingerprint,
    node_fingerprint,
    statement_fingerprint,
)


class ItemKind(StrEnum):
    STATEMENT = "statement"
    NODE = "node"
    EDGE = "edge"
    CHANGE = "change"


class Verdict(StrEnum):
    APPROVED = "approved"
    EDITED = "edited"
    REJECTED = "rejected"


class Reason(StrEnum):
    """The review classes (section 6A), for a rejection, an edit or a delete."""

    WRONG_QUOTE = "wrong_quote"
    WRONG_SPEAKER = "wrong_speaker"
    WRONG_TYPE = "wrong_type"
    OVER_REACH = "over_reach"
    DUPLICATE = "duplicate"
    OTHER = "other"


# What the owner may change on each kind of item. Never a quote or a speaker.
STATEMENT_FIELDS = ("text", "kind", "about_time_text", "about_from", "about_to")
# What the owner may say about how a rune was put together (D-188): quotes that do not
# belong to it, by statement id, and what was folded in that is a rune of its own, by
# `folded_key`. Allowed on one that joins a rune in the atlas as well.
REGROUPING = ("left_out", "made_own")
NODE_FIELDS = ("name", "description", "type", "kind", "attributes", "life_area", "aliases")
# A concept already in the atlas can also be shown in other life areas, and be placed in
# chapters of the owner's life.
COMMITTED_NODE_FIELDS = (*NODE_FIELDS, "also_in", "chapters")
EDGE_FIELDS = (
    "type",
    "from_node_id",
    "to_node_id",
    "context_event_id",
    "valid_from",
    "valid_to",
    "attributes",
)


@dataclass(frozen=True)
class ProposedItem:
    kind: ItemKind
    key: str
    fingerprint: str


@dataclass(frozen=True)
class Ruling:
    """One decision, as commit needs it."""

    verdict: Verdict
    edited_payload: dict[str, Any] | None = None
    as_new: bool = False


@dataclass
class Applied:
    """A proposal with the owner's decisions applied. Counts only; safe to log."""

    drafts: list[dict[str, Any]]
    proposal: dict[str, Any]
    rejected: dict[str, int] = field(default_factory=dict)

    def count(self, kind: ItemKind) -> None:
        self.rejected[kind.value] = self.rejected.get(kind.value, 0) + 1


def is_reviewed(node: Mapping[str, Any]) -> bool:
    """An existing concept that is only a relationship's end proposes nothing about itself."""
    return bool(node["is_new"] or node["evidence"])


def folded_key(folded: Mapping[str, Any]) -> str:
    """What was folded into a rune is named by its type and name, as a run after this one
    would find it again."""
    return f"{folded['type']}|{folded['name']}"


def folded_in(node: Mapping[str, Any]) -> list[dict[str, Any]]:
    """What a proposed rune holds besides itself. The one it took its name from is itself."""
    itself = (node["type"], normalize_name(node["name"]))
    found = {folded_key(f): f for f in node.get("folded", [])}
    return [f for f in found.values() if (f["type"], normalize_name(f["name"])) != itself]


def staying(node: Mapping[str, Any], payload: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """The evidence a rune keeps, once the owner has said what does not belong to it.

    Words that something else folded in also rests on stay with the rune.
    """
    payload = payload or {}
    out, own = set(payload.get("left_out", [])), set(payload.get("made_own", []))
    apart = [f for f in folded_in(node) if folded_key(f) in own]
    if apart:
        gone = {s for f in apart for s in f["statement_ids"]}
        names = {folded_key(f) for f in apart}
        for other in node.get("folded", []):
            if folded_key(other) not in names:
                gone -= set(other["statement_ids"])
        out |= gone
    return [link for link in node["evidence"] if link["statement_id"] not in out]


def _made_own(node: Mapping[str, Any], payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The runes the owner took out of this one. They come without connections: those were
    found for the whole."""
    own = set(payload.get("made_own", []))
    live = {link["statement_id"] for link in node["evidence"]}
    made = []
    for folded in folded_in(node):
        # As it was read before it joined: joining can change how a statement stands
        # behind the whole, and a hypothesis must come back a hypothesis (rule 11).
        # A proposal from before these were kept has only the rune's own.
        links = folded.get("links") or [
            e for e in node["evidence"] if e["statement_id"] in folded["statement_ids"]
        ]
        evidence = [e for e in links if e["statement_id"] in live]
        if folded_key(folded) not in own or not evidence:
            continue
        made.append(
            {
                "node_id": str(new_id()),
                "is_new": True,
                "type": folded["type"],
                "name": folded["name"],
                "description": folded.get("description") or "",
                "kind": folded.get("kind"),
                "attributes": dict(folded.get("attributes") or {}),
                "names": [folded["name"]],
                "evidence": copy.deepcopy(evidence),
                "folded": [],
            }
        )
    return made


def edge_key(edge: Mapping[str, Any]) -> str:
    """An edge has no id until it is written; its type and ends name it in the proposal."""
    context = edge.get("context_event_id") or ""
    return f"{edge['type']}|{edge['from_node_id']}|{edge['to_node_id']}|{context}"


def change_key(change: Mapping[str, Any]) -> str:
    """A proposal holds one change of each kind per item, so the two name it."""
    return f"{change['action']}|{change['target_id']}"


def statement_span(draft: Mapping[str, Any], segment_starts: Mapping[str, int]) -> tuple[int, int]:
    """The quote's span in the whole source, as stored on the statement."""
    start = segment_starts[draft["segment_id"]]
    return start + int(draft["quote_start"]), start + int(draft["quote_end"])


def proposed_items(
    source_id: uuid.UUID,
    drafts: list[dict[str, Any]],
    proposal: Mapping[str, Any],
    segment_starts: Mapping[str, int],
) -> list[ProposedItem]:
    items = [
        ProposedItem(
            ItemKind.STATEMENT,
            draft["id"],
            statement_fingerprint(source_id, *statement_span(draft, segment_starts)),
        )
        for draft in drafts
    ]
    node_prints: dict[str, str] = {}
    for node in proposal["nodes"]:
        node_prints[node["node_id"]] = node_fingerprint(node["type"], node["name"])
        if is_reviewed(node):
            items.append(ProposedItem(ItemKind.NODE, node["node_id"], node_prints[node["node_id"]]))
    for edge in proposal["edges"]:
        items.append(
            ProposedItem(
                ItemKind.EDGE,
                edge_key(edge),
                edge_fingerprint(
                    edge["type"],
                    node_prints.get(edge["from_node_id"], ""),
                    node_prints.get(edge["to_node_id"], ""),
                ),
            )
        )
    items += [
        ProposedItem(
            ItemKind.CHANGE,
            change_key(change),
            change_fingerprint(change["action"], change["target_id"], change["to"]),
        )
        for change in proposal.get("changes", [])
    ]
    return items


# Looks up an existing node's kind, description and attributes, for a match split off as new.
type ExistingLookup = Callable[[str], dict[str, Any]]


def apply_rulings(
    drafts: list[dict[str, Any]],
    proposal: Mapping[str, Any],
    rulings: Mapping[tuple[ItemKind, str], Ruling],
    existing: ExistingLookup,
) -> Applied:
    """Apply approved, edited and rejected verdicts. An item with no ruling is approved.

    Cascades, as section 6A sets them out: a rejected statement is removed as evidence
    everywhere; a rejected concept takes the relationships that need it (an Event that
    is only a relationship's context is cleared from it); a new concept or a
    relationship left with no evidence is rejected with it, and so is a change. What the
    owner took out of a rune (D-188) is written as a rune of its own, even when the rune
    it was in is rejected or left out with nothing to rest on.
    """
    out = Applied(drafts=[], proposal={**proposal, "nodes": [], "edges": [], "changes": []})

    def ruling(kind: ItemKind, key: str) -> Ruling:
        return rulings.get((kind, key), Ruling(Verdict.APPROVED))

    for draft in drafts:
        decided = ruling(ItemKind.STATEMENT, draft["id"])
        if decided.verdict is Verdict.REJECTED:
            out.count(ItemKind.STATEMENT)
            continue
        draft = dict(draft)
        if decided.verdict is Verdict.EDITED and decided.edited_payload:
            for name in STATEMENT_FIELDS:
                if name in decided.edited_payload:
                    draft[name] = decided.edited_payload[name]
        out.drafts.append(draft)

    # A statement that is not among the drafts was deleted by the owner after the proposal.
    kept_statements = {draft["id"] for draft in out.drafts}

    def live_evidence(links: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [link for link in links if link["statement_id"] in kept_statements]

    renamed: dict[str, str] = {}  # Proposal node id -> the id it is written under.
    dropped: set[tuple[str, str]] = set()  # (type, name) of concepts left out.
    taken_out: list[dict[str, Any]] = []  # Runes the owner took out of the one they were in.
    for node in proposal["nodes"]:
        decided = ruling(ItemKind.NODE, node["node_id"])
        if decided.verdict is Verdict.REJECTED:
            out.count(ItemKind.NODE)
            dropped.add((node["type"], node["name"]))
            if decided.edited_payload:
                # What the owner took out of it first is a rune of its own all the same.
                rest = {**node, "evidence": live_evidence(node["evidence"])}
                taken_out += _made_own(rest, decided.edited_payload)
            continue
        node = copy.deepcopy(node)
        had_evidence = bool(node["evidence"])
        node["evidence"] = live_evidence(node["evidence"])
        if decided.verdict is Verdict.EDITED and decided.edited_payload:
            own = _made_own(node, decided.edited_payload)
            node["evidence"] = staying(node, decided.edited_payload)
            # Their names are theirs, or the next source would find this rune by them.
            theirs = {normalize_name(o["name"]) for o in own if o["type"] == node["type"]}
            node["names"] = [n for n in node["names"] if normalize_name(n) not in theirs]
            taken_out += own
        if not node["is_new"] and decided.as_new:
            # The owner says this is not the existing concept: it becomes a new one.
            renamed[node["node_id"]] = str(new_id())
            node = {**node, **existing(node["node_id"]), "node_id": renamed[node["node_id"]]}
            node["is_new"] = True
            node["as_new"] = True  # Commit must not fold it back into a same-named concept.
        if node["is_new"] and decided.verdict is Verdict.EDITED and decided.edited_payload:
            _edit_node(node, decided.edited_payload)
        if node["is_new"] and had_evidence and not node["evidence"]:
            out.count(ItemKind.NODE)  # Left with no approved evidence.
            dropped.add((proposal_type(proposal, node), node["name"]))
            continue
        out.proposal["nodes"].append(node)

    out.proposal["nodes"] += taken_out
    kept = {node["node_id"] for node in out.proposal["nodes"]}
    for edge in proposal["edges"]:
        decided = ruling(ItemKind.EDGE, edge_key(edge))
        edge = copy.deepcopy(edge)
        if decided.verdict is Verdict.EDITED and decided.edited_payload:
            for name in EDGE_FIELDS:
                if name in decided.edited_payload:
                    edge[name] = decided.edited_payload[name]
        for end in ("from_node_id", "to_node_id", "context_event_id"):
            if edge.get(end) in renamed:
                edge[end] = renamed[edge[end]]
        if edge.get("context_event_id") and edge["context_event_id"] not in kept:
            edge["context_event_id"] = None
        edge["evidence"] = live_evidence(edge["evidence"])
        if (
            decided.verdict is Verdict.REJECTED
            or edge["from_node_id"] not in kept
            or edge["to_node_id"] not in kept
            or not edge["evidence"]
        ):
            out.count(ItemKind.EDGE)
            continue
        out.proposal["edges"].append(edge)
    for change in proposal.get("changes", []):
        answer = rulings.get((ItemKind.CHANGE, change_key(change)))
        rests_on = kept_statements & set(change["statement_ids"])
        # Never made without the owner's own yes, unlike an item with no ruling above.
        if answer is None or answer.verdict is not Verdict.APPROVED or not rests_on:
            out.count(ItemKind.CHANGE)
            continue
        out.proposal["changes"].append(change)
    # The matching log keeps no entry for a concept the owner left out.
    out.proposal["decisions"] = [
        d
        for d in proposal.get("decisions", [])
        if (d["proposed"]["type"], d["proposed"]["name"]) not in dropped
    ]
    return out


def proposal_type(proposal: Mapping[str, Any], node: Mapping[str, Any]) -> str:
    """The type a node was proposed with, before any edit."""
    for original in proposal["nodes"]:
        if original["node_id"] == node["node_id"]:
            return str(original["type"])
    return str(node["type"])


def _edit_node(node: dict[str, Any], payload: Mapping[str, Any]) -> None:
    owner_set = set(node.get("owner_set", []))
    if "name" in payload and payload["name"] != node["name"]:
        node["names"] = [*node["names"], node["name"]]  # The proposed name stays an alias.
        node["name"] = payload["name"]
        owner_set.add("name")
    for name in ("description", "type", "kind", "attributes"):
        if name in payload:
            node[name] = payload[name]
    if payload.get("life_area"):
        node["life_area"] = payload["life_area"]
        owner_set.add("life_area")
    if "aliases" in payload:
        node["names"] = list(dict.fromkeys([node["name"], *payload["aliases"]]))
    node["owner_set"] = sorted(owner_set)
