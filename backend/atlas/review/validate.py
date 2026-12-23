"""Checks on an owner's edit, before it is stored: the vocabulary, endpoints and the rules.

Shared by the review window and by item edits after commit. An edit that breaks a
rule is refused with a code and a plain reason. No content goes into either.
"""

import datetime
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from atlas.domain import rules
from atlas.domain.chapters import Chapter, in_order
from atlas.domain.generated.vocabulary import (
    CORE_TYPES,
    EDGE_ATTRIBUTE_MODELS,
    ENDPOINTS,
    KIND_REQUIRED,
    NODE_ATTRIBUTE_MODELS,
    NODE_KINDS,
    RELATIONSHIP_PHASE,
    LifeArea,
    NodeType,
    RelationshipType,
    StatementKind,
)
from atlas.domain.rules import EvidenceFact
from atlas.domain.text import collapse_whitespace
from atlas.review.items import COMMITTED_NODE_FIELDS, EDGE_FIELDS, NODE_FIELDS, STATEMENT_FIELDS

MAX_NAME_CHARS = 200
MAX_TEXT_CHARS = 2000
EDITABLE_NODE_TYPES = frozenset(CORE_TYPES | {NodeType.UNSORTED})


class EditRefused(Exception):
    """An edit the vocabulary or a rule does not allow. Code and reason hold no content."""

    def __init__(self, code: str, reason: str, *, keys: Sequence[str] = ()) -> None:
        super().__init__(code)
        self.code = code
        self.reason = reason
        self.keys = list(keys)  # Items the owner must confirm losing, for example.


@dataclass(frozen=True)
class EdgeEnd:
    """A relationship touching the node being edited, as the type check needs it."""

    key: str
    type: str
    from_type: str
    to_type: str
    from_is_node: bool  # The edited node is the `from` end (else the `to` end).
    context_is_node: bool = False


@dataclass
class NodeEdit:
    payload: dict[str, Any]
    # Relationships that a type change leaves invalid; the owner confirmed losing them.
    dropped_edges: list[str] = field(default_factory=list)


def _only(payload: Mapping[str, Any], allowed: Sequence[str], what: str) -> None:
    extra = set(payload) - set(allowed)
    if extra:
        raise EditRefused(
            "field_not_editable", f"Only these can change on a {what}: {', '.join(allowed)}."
        )


def _date(value: object, name: str) -> str | None:
    if value in (None, ""):
        return None
    try:
        return datetime.date.fromisoformat(str(value)).isoformat()
    except ValueError as error:
        raise EditRefused("invalid_date", f"{name} must be a date (YYYY-MM-DD).") from error


def _text(value: object, name: str, limit: int, *, required: bool) -> str | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise EditRefused("empty_field", f"{name} cannot be empty.")
        return None
    if not isinstance(value, str):
        raise EditRefused("invalid_field", f"{name} must be text.")
    return collapse_whitespace(value)[:limit]


def clean_statement_edit(
    payload: Mapping[str, Any], current: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """Restated text, kind and about-time. Never the quote or the speaker.

    `current` holds the statement's stored about-dates, so a change to one end of the
    period is checked against the other.
    """
    current = current or {}
    if "quote" in payload or "speaker_role" in payload:
        raise EditRefused("quote_not_editable", "A quote is verbatim and its speaker is fixed.")
    _only(payload, STATEMENT_FIELDS, "statement")
    out: dict[str, Any] = {}
    if "text" in payload:
        out["text"] = _text(payload["text"], "The restated text", MAX_TEXT_CHARS, required=True)
    if "kind" in payload:
        try:
            out["kind"] = StatementKind(str(payload["kind"])).value
        except ValueError as error:
            raise EditRefused("unknown_kind", "That is not a statement kind.") from error
    if "about_time_text" in payload:
        out["about_time_text"] = _text(
            payload["about_time_text"], "About when", 200, required=False
        )
    for name in ("about_from", "about_to"):
        if name in payload:
            out[name] = _date(payload[name], name)
    start = out.get("about_from", current.get("about_from"))
    stop = out.get("about_to", current.get("about_to"))
    if start and stop and str(start) > str(stop):
        raise EditRefused("invalid_dates", "The start of a period cannot be after its end.")
    return out


def clean_node_edit(
    current: Mapping[str, Any],
    payload: Mapping[str, Any],
    facts: Sequence[EvidenceFact],
    edges: Sequence[EdgeEnd],
    *,
    confirm: bool = False,
    committed: bool = False,
) -> NodeEdit:
    """Name, description, type, kind, type-specific fields, home life area, aliases.

    `committed` is true for a concept already in the atlas, which can also be given
    other life areas to appear in (`also_in`) and chapters it belongs to (`chapters`).

    `current` holds the node's type, kind and attributes. `facts` is its evidence, for
    the diagnosis rule. A type change must leave every relationship valid; the ones it
    would not are refused until the owner confirms they go.
    """
    _only(payload, COMMITTED_NODE_FIELDS if committed else NODE_FIELDS, "concept")
    out: dict[str, Any] = {}
    if "name" in payload:
        out["name"] = _text(payload["name"], "The name", MAX_NAME_CHARS, required=True)
    if "description" in payload:
        out["description"] = (
            _text(payload["description"], "The description", MAX_TEXT_CHARS, required=False) or ""
        )
    node_type = str(payload.get("type", current["type"]))
    try:
        typed = NodeType(node_type)
    except ValueError as error:
        raise EditRefused("unknown_type", "That is not a concept type.") from error
    if typed not in EDITABLE_NODE_TYPES:
        raise EditRefused("unknown_type", "That type is written only by analysis.")
    if "type" in payload:
        out["type"] = typed.value
    type_changed = typed.value != current["type"]

    kind = payload["kind"] if "kind" in payload else (None if type_changed else current.get("kind"))
    kind = kind or None
    if kind is not None and kind not in NODE_KINDS.get(typed, frozenset()):
        raise EditRefused("kind_not_allowed", "That kind does not belong to this type.")
    if kind is None and typed in KIND_REQUIRED:
        raise EditRefused("kind_required", "This type needs a kind.")
    if "kind" in payload or type_changed:
        out["kind"] = kind
    if rules.is_diagnosis(typed.value, kind) and not rules.diagnosis_allowed(facts):
        raise EditRefused(
            "diagnosis_without_explicit_statement",
            "A diagnosis needs a statement in which you or your therapist named it.",
        )

    if "attributes" in payload or type_changed:
        raw = payload.get("attributes", {} if type_changed else current.get("attributes", {}))
        if not isinstance(raw, dict):
            raise EditRefused("invalid_attributes", "Fields must be a set of named values.")
        model = NODE_ATTRIBUTE_MODELS.get(typed)
        if model is None:
            out["attributes"] = raw if typed is NodeType.UNSORTED else {}
        else:
            known = {
                k: v
                for k, v in raw.items()
                if k in model.model_fields and k != "is_self" and v not in (None, "")
            }
            try:
                out["attributes"] = model(**known).model_dump(mode="json", exclude_none=True)
            except ValidationError as error:
                raise EditRefused(
                    "invalid_attributes", "A field does not fit this type."
                ) from error
        if current.get("attributes", {}).get("is_self"):
            out["attributes"]["is_self"] = True

    if "life_area" in payload:
        if payload["life_area"] in (None, ""):
            out["life_area"] = None
        else:
            try:
                out["life_area"] = LifeArea(str(payload["life_area"])).value
            except ValueError as error:
                raise EditRefused("unknown_life_area", "That is not a life area.") from error
    if "also_in" in payload:
        areas = payload["also_in"]
        try:
            assert isinstance(areas, list)
            out["also_in"] = sorted({LifeArea(str(area)).value for area in areas})
        except (AssertionError, ValueError) as error:
            raise EditRefused("unknown_life_area", "That is not a life area.") from error
    if "chapters" in payload:
        chapters = payload["chapters"]
        try:
            assert isinstance(chapters, list)
            out["chapters"] = [c.value for c in in_order({Chapter(str(c)) for c in chapters})]
        except (AssertionError, ValueError) as error:
            raise EditRefused("unknown_chapter", "That is not a chapter.") from error
        if out["chapters"] and current.get("attributes", {}).get("is_self"):
            raise EditRefused("system_node", "You are in every chapter of your own life.")
    if "aliases" in payload:
        aliases = payload["aliases"]
        if not isinstance(aliases, list) or not all(isinstance(a, str) for a in aliases):
            raise EditRefused("invalid_aliases", "Other names must be a list of text.")
        out["aliases"] = [
            a for a in (_text(a, "A name", MAX_NAME_CHARS, required=False) for a in aliases) if a
        ]

    broken = [e.key for e in edges if not _still_valid(e, typed)] if type_changed else []
    if broken and not confirm:
        raise EditRefused(
            "relationships_would_go",
            "Changing the type removes relationships that only fit the old type. Confirm to go on.",
            keys=broken,
        )
    return NodeEdit(out, broken)


def _still_valid(edge: EdgeEnd, new_type: NodeType) -> bool:
    if edge.context_is_node:
        return new_type is NodeType.EVENT
    allowed_from, allowed_to = ENDPOINTS[RelationshipType(edge.type)]
    from_type = new_type.value if edge.from_is_node else edge.from_type
    to_type = edge.to_type if edge.from_is_node else new_type.value
    return NodeType(from_type) in allowed_from and NodeType(to_type) in allowed_to


def clean_edge_edit(
    current: Mapping[str, Any],
    payload: Mapping[str, Any],
    node_types: Mapping[str, str],
) -> dict[str, Any]:
    """Type, either end, the Event it happened in, valid from and to.

    `current` holds the relationship's type and ends; `node_types` maps each node a
    relationship may point at to its type.
    """
    _only(payload, EDGE_FIELDS, "relationship")
    out: dict[str, Any] = {}
    try:
        rel = RelationshipType(str(payload.get("type", current["type"])))
    except ValueError as error:
        raise EditRefused("unknown_relationship", "That is not a relationship type.") from error
    if RELATIONSHIP_PHASE[rel] != 1:
        raise EditRefused("unknown_relationship", "That relationship is written only by analysis.")
    ends = {end: str(payload.get(end, current[end])) for end in ("from_node_id", "to_node_id")}
    for end in ends.values():
        if end not in node_types:
            raise EditRefused("unknown_endpoint", "Both ends must be concepts in the atlas.")
    if ends["from_node_id"] == ends["to_node_id"]:
        raise EditRefused("self_relationship", "A relationship needs two different concepts.")
    allowed_from, allowed_to = ENDPOINTS[rel]
    if (
        NodeType(node_types[ends["from_node_id"]]) not in allowed_from
        or NodeType(node_types[ends["to_node_id"]]) not in allowed_to
    ):
        raise EditRefused("endpoints_not_allowed", "This relationship cannot join these two types.")
    if "type" in payload:
        out["type"] = rel.value
    for end in ("from_node_id", "to_node_id"):
        if end in payload:
            out[end] = ends[end]
    if "context_event_id" in payload:
        context = payload["context_event_id"] or None
        if context is not None and node_types.get(str(context)) != NodeType.EVENT.value:
            raise EditRefused("context_not_event", "A relationship can only happen in an Event.")
        out["context_event_id"] = str(context) if context else None
    for name in ("valid_from", "valid_to"):
        if name in payload:
            out[name] = _date(payload[name], name)
    start = out.get("valid_from", current.get("valid_from"))
    stop = out.get("valid_to", current.get("valid_to"))
    if start and stop and str(start) > str(stop):
        raise EditRefused("invalid_dates", "A relationship cannot end before it starts.")
    if "attributes" in payload or "type" in payload:
        raw = payload.get("attributes", {})
        model = EDGE_ATTRIBUTE_MODELS.get(rel)
        if model is None or not isinstance(raw, dict):
            out["attributes"] = {}
        else:
            known = {
                k: v for k, v in raw.items() if k in model.model_fields and v not in (None, "")
            }
            try:
                out["attributes"] = model(**known).model_dump(mode="json", exclude_none=True)
            except ValidationError as error:
                raise EditRefused(
                    "invalid_attributes", "A field does not fit this relationship."
                ) from error
    return out
