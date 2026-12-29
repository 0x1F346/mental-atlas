"""Bringing together what one source said in several ways, before the owner sees it (D-185).

A source is read in windows, so one thing said early and again late, in other words, is
two candidates. This step looks at every candidate of the whole source at once and folds
those that come from the same place into one rune. What was folded in is kept beside it:
its statements become the rune's evidence, and the review shows its name.

Only things of one type are the same thing. A sensation is not the feeling it comes with.
Three cases file something under another type. A position on an open question goes behind
the question, a Situation named "whether ...", and there it is only implied. A circumstance
that was read as something else is that Situation, and keeps what was said of it. Something
done once, that was read as a Behaviour, is an Event.

The model says what belongs together. Code decides what is done about it: a group that
names something it was not shown, or that would touch what is already in the atlas, is
left as separate candidates. Nothing said is ever lost here.
"""

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING, Any

from atlas.domain.generated.vocabulary import (
    ENDPOINTS,
    EvidenceBasis,
    EvidenceStance,
    NodeType,
    RelationshipType,
    SpeakerRole,
)
from atlas.domain.people import is_pronoun
from atlas.domain.text import collapse_whitespace, normalize_name
from atlas.logging import get_logger
from atlas.pipeline.matching import INNER_TYPES, Candidate
from atlas.pipeline.prompts import load_prompt
from atlas.pipeline.stages import StageError
from atlas.pipeline.statements import ROLE_LABELS, add_usage
from atlas.providers.base import TextBlock, ToolCall

if TYPE_CHECKING:
    from atlas.pipeline.concepts import EdgeDraft, Pending, Working
    from atlas.pipeline.runner import StageContext

log = get_logger("atlas.pipeline.grouping")

PROMPT = "group"
EXPLICIT, IMPLIED = EvidenceBasis.EXPLICIT.value, EvidenceBasis.IMPLIED.value
PROMPT_VERSION = 6
PURPOSE = "concepts_group"
# How many runes already in the atlas one question shows, nearest first.
MOST_NEAR = 60
MAX_NAME_CHARS = 200
MAX_TOKENS = 16000
# What a rune formed here may be. An Event only for something done once: people, groups
# and traits, and with them every diagnosis, are never formed or folded here.
FORMED_TYPES = INNER_TYPES | {NodeType.EVENT.value}
# Left out of a group, and not a reason to refuse the rest of it.
OTHER_TYPE = "other_type"
_DONE_ONCE = (NodeType.BEHAVIOUR.value, NodeType.EVENT.value)


def _same_thing(was: str, now: str) -> bool:
    """Whether a candidate of one type is the very thing a rune of another names. Then its
    names are the rune's names, and what was said outright of it was said of the rune."""
    return was == now or (was, now) == _DONE_ONCE


def _open_question(name: str) -> bool:
    """A Situation the person is still deciding. The prompt asks for it to be named so."""
    return normalize_name(name).startswith("whether ")


def _fitting(members: "list[Pending]", formed: str, question: bool) -> "list[Pending]":
    """The members that may be part of a rune of this type."""
    if formed != NodeType.SITUATION.value:
        return [member for member in members if _same_thing(member.type, formed)]
    if question:
        return members
    # A circumstance takes in more of itself, or the one candidate that was it all along.
    return members if len(members) == 1 else [m for m in members if m.type == formed]


TOOL: dict[str, Any] = {
    "name": "group_candidates",
    "description": "Say which candidates come from the same place, and what each rune is.",
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["runes"],
        "properties": {
            "runes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["members", "joins", "type", "name", "description"],
                    "properties": {
                        "members": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Handles of the candidates it takes in: C2, C7.",
                        },
                        "joins": {"type": "string", "description": "A handle: N4. Or empty."},
                        "type": {"type": "string", "enum": sorted(FORMED_TYPES)},
                        "name": {"type": "string"},
                        "description": {"type": "string", "description": "One plain sentence."},
                    },
                },
            }
        },
    },
}


@dataclass
class Grouped:
    """What came of asking."""

    # What the model returned, for the run's record. None when it was not asked, or declined.
    output: dict[str, Any] | None = None
    formed: int = 0
    folded: int = 0  # Candidates that are now part of another rune.
    refused: int = 0  # Groups that were left as they were.
    counts: dict[str, int] = field(default_factory=dict)  # Why, by code.

    def refuse(self, code: str) -> None:
        self.refused += 1
        self.counts[code] = self.counts.get(code, 0) + 1


def consolidate(ctx: "StageContext", work: "Working", usage: dict[str, int]) -> Grouped:
    """Fold the candidates of one source that are the same thing. Changes `work` in place.

    With fewer than two candidates no model is asked. A model that declines leaves the
    candidates as they were read.
    """
    fresh = [p for p in work.pending.values() if p.node_id is None and p.type in INNER_TYPES]
    if len(fresh) < 2:
        return Grouped()
    candidates = {f"C{i}": pending for i, pending in enumerate(fresh, start=1)}
    near = {f"N{i}": node for i, node in enumerate(_near(work), start=1)}
    chosen = ctx.models
    request = ToolCall(
        chosen.concepts,
        [TextBlock(load_prompt(PROMPT, PROMPT_VERSION))],
        [TextBlock(render(work, candidates, near))],
        TOOL,
        max_tokens=MAX_TOKENS,
        purpose=PURPOSE,
        effort=chosen.concepts_effort,
        fallbacks=chosen.fallbacks,
        context={
            "candidates": {
                handle: {"type": p.type, "name": p.name} for handle, p in candidates.items()
            },
            "near": {handle: {"type": n.type, "name": n.name} for handle, n in near.items()},
        },
    )
    try:
        result = ctx.providers.extraction.call(request)
    except StageError as error:
        if error.retryable:
            raise
        log.warning("grouping.not_asked", code=error.code, source_id=ctx.source.id)
        return Grouped()
    add_usage(usage, result.usage)
    return apply(work, result.data, candidates, near)


def _near(work: "Working") -> list[Candidate]:
    """The runes already in the atlas that this source came near: those it speaks of
    first, then those the windows were shown."""
    spoken = [p.node_id for p in work.pending.values() if p.node_id is not None]
    ids = dict.fromkeys([*spoken, *work.handles.values()])
    nodes = [work.existing[node_id] for node_id in ids if node_id in work.existing]
    return [n for n in nodes if n.type in INNER_TYPES and not n.is_system][:MOST_NEAR]


def render(
    work: "Working", candidates: Mapping[str, "Pending"], near: Mapping[str, Candidate]
) -> str:
    """The candidates, what is near them, and the statements they rest on, in the order said."""
    handle_of = {statement.id: handle for handle, statement in work.statements.items()}
    cited = {e.statement_id for p in candidates.values() for e in p.evidence}
    lines = ["Candidates:"]
    for handle, pending in candidates.items():
        on = ", ".join(
            handle_of[e.statement_id]
            + (" (against)" if e.stance == EvidenceStance.CONTRADICTS.value else "")
            for e in pending.evidence
        )
        lines.append(
            f"[{handle}] {pending.type}: {pending.name}. {pending.description}".rstrip()
            + f" | {on}"
        )
    lines += ["", "Runes already in the atlas near these:"]
    lines += [
        f"[{handle}] {node.type}: {node.name}. {node.description or ''}".rstrip()
        for handle, node in near.items()
    ] or ["(none)"]
    lines += ["", "Statements:"]
    lines += [
        f'[{handle}] {ROLE_LABELS[s.speaker_role]}: {s.text} | quote: "{s.quote}"'
        for handle, s in work.statements.items()
        if s.id in cited
    ]
    lines += ["", "Form the runes that should be formed."]
    return "\n".join(lines)


def apply(
    work: "Working",
    data: Mapping[str, Any],
    candidates: Mapping[str, "Pending"],
    near: Mapping[str, Candidate],
) -> Grouped:
    """Make the groups that hold up. One that does not leaves its members as they were."""
    grouped = Grouped(output=dict(data))
    taken: set[str] = set()
    moved: dict[str, str] = {}  # A folded candidate's key -> the key it is now part of.
    items = data.get("runes")
    for item in items if isinstance(items, list) else []:
        members = _members(item, candidates, taken)
        if isinstance(members, str):
            grouped.refuse(members)
            continue
        joins = str(item.get("joins") or "").strip().strip("[]")
        name = collapse_whitespace(str(item.get("name") or ""))[:MAX_NAME_CHARS]
        formed = near[joins].type if joins in near else str(item.get("type") or "")
        if joins and joins not in near:
            grouped.refuse("unknown_rune")
            continue
        if not joins and (not name or is_pronoun(name) or formed not in FORMED_TYPES):
            grouped.refuse("not_a_rune")
            continue
        question = formed == NodeType.SITUATION.value and _open_question(
            near[joins].name if joins else name
        )
        # What is of another type is another thing, and stays as it was read.
        fitting = _fitting(members, formed, question)
        partial = len(fitting) < len(members)
        if partial:
            grouped.counts[OTHER_TYPE] = (
                grouped.counts.get(OTHER_TYPE, 0) + len(members) - len(fitting)
            )
        members = fitting
        if not members:
            grouped.refuse("nothing_fits")
            continue
        if joins:
            target = work.existing_pending(near[joins].id)
            folding = members
        else:
            target, folding = members[0], members[1:]
            # A circumstance under another type is the same thing. A position is not.
            same = _same_thing(target.type, formed) or (
                formed == NodeType.SITUATION.value and not question
            )
            # A description written for more than the rune takes in says too much of it:
            # with something left out, the first member keeps its own (D-204).
            description = "" if partial else str(item.get("description") or "")
            if same:
                name, description = _in_own_words(work, members, name, description)
            # Two runes of one type never share a name. A candidate that already has the
            # name is the same thing and joins; anything else that has it stands.
            others = _named(work, formed, name, members)
            shown = {candidate.key for candidate in candidates.values()}
            if any(o.key not in shown or o.key in taken for o in others):
                grouped.refuse("name_taken")
                continue
            members = [*members, *others]
            folding = members[1:]
            _become(target, members, formed, name, description, same=same)
        for member in folding:
            _fold_into(target, member, joining=bool(joins))
            moved[member.key] = target.key
            del work.pending[member.key]
        _named_outright(work, target)
        taken |= {member.key for member in members}
        grouped.formed += 1
        grouped.folded += len(folding)
    work.by_name = {name: moved.get(key, key) for name, key in work.by_name.items()}
    work.edges = _repoint(work, moved)
    return grouped


def _named(work: "Working", formed: str, name: str, members: "list[Pending]") -> "list[Pending]":
    """What else in this source already has the type and name a group would take."""
    wanted, inside = normalize_name(name), {member.key for member in members}
    return [
        pending
        for key, pending in work.pending.items()
        if key not in inside and pending.type == formed and normalize_name(pending.name) == wanted
    ]


def _named_outright(work: "Working", target: "Pending") -> None:
    """A feeling is named outright only by words that name it, under the name the rune
    now has. The reading checked this against each candidate's own name, which another
    name has since replaced: the rune is not stated by words for a different feeling."""
    from atlas.pipeline.concepts import _names_the_feeling

    if target.type != NodeType.FEELING.value:
        return
    by_id = {statement.id: statement for statement in work.statements.values()}
    for link in target.evidence:
        said = by_id.get(link.statement_id)
        if link.basis == EXPLICIT and (said is None or not _names_the_feeling(target.name, said)):
            link.basis = IMPLIED


def _members(
    item: object, candidates: Mapping[str, "Pending"], taken: set[str]
) -> "list[Pending] | str":
    if not isinstance(item, dict) or not isinstance(item.get("members"), list):
        return "malformed"
    handles = list(dict.fromkeys(str(m).strip().strip("[]") for m in item["members"]))
    if not handles or any(handle not in candidates for handle in handles):
        return "unknown_candidate"
    members = [candidates[handle] for handle in handles]
    if any(member.key in taken for member in members):
        return "in_two_groups"
    return members


def _folded(member: "Pending") -> dict[str, Any]:
    """What the review shows of a candidate that became part of a rune, and what it is
    made a rune of its own from, if the owner says so."""
    return {
        "type": member.type,
        "name": member.name,
        "description": member.description,
        "kind": member.kind,
        "attributes": dict(member.attributes),
        "statement_ids": list(dict.fromkeys(e.statement_id for e in member.evidence)),
        # As it was read, before joining: a rune made its own again gets these back.
        "links": [asdict(e) for e in member.evidence],
    }


def _in_own_words(
    work: "Working", members: "list[Pending]", name: str, description: str
) -> tuple[str, str]:
    """The name a rune takes when it brings together what the owner said and what was
    only said of them (D-197).

    An observation may stand behind something the owner said: that is evidence. The rune
    is then named as the owner put it, never in words only someone else used, and never
    in a blend of the two.
    """
    by_id = {statement.id: statement for statement in work.statements.values()}

    def own(member: "Pending") -> bool:
        return any(
            link.basis == EvidenceBasis.EXPLICIT.value
            and link.stance == EvidenceStance.SUPPORTS.value
            and link.statement_id in by_id
            and by_id[link.statement_id].speaker_role == SpeakerRole.SELF.value
            for link in member.evidence
        )

    said = [member for member in members if own(member)]
    if not said or len(said) == len(members):
        return name, description
    wanted = normalize_name(name)
    kept = next((m for m in said if normalize_name(m.name) == wanted), said[0])
    return kept.name, kept.description if kept.name != name else description


def _become(
    target: "Pending",
    members: "list[Pending]",
    formed: str,
    name: str,
    description: str,
    *,
    same: bool,
) -> None:
    """Turn the first member into the rune the group forms, before the others join it."""
    renamed = normalize_name(name) != normalize_name(target.name)
    if len(members) > 1 or renamed or target.type != formed:
        target.folded = [_folded(target)]
    # Another way of saying the same thing is one of its names. A position on a question
    # is not, and it does not name the question outright either.
    names = [name, *(n for n in target.names if same)]
    if not same:
        for link in target.evidence:
            link.basis = IMPLIED
    # One kind among them is the rune's kind. Two different kinds are none.
    kinds = {member.kind for member in members if member.type == formed and member.kind}
    target.kind = kinds.pop() if len(kinds) == 1 else None
    if target.type != formed:
        target.attributes = {}
        if formed == NodeType.EVENT.value and target.type == NodeType.BEHAVIOUR.value:
            target.attributes = {"occurrence": "happened"}
    target.type, target.name = formed, name
    target.names = _unlike(names)
    target.description = collapse_whitespace(description) or target.description


def _fold_into(target: "Pending", member: "Pending", *, joining: bool) -> None:
    if joining and not target.folded:
        target.folded = []
    target.folded.append(_folded(member))
    same = _same_thing(member.type, target.type)
    if same:
        target.names = _unlike([*target.names, *member.names])
        if not joining and member.type == target.type:
            target.attributes = {**member.attributes, **target.attributes}
    seen = {(e.statement_id, e.stance) for e in target.evidence}
    for link in member.evidence:
        if not same:
            link.basis = IMPLIED
        # One basis for one statement: named outright by any of them is named outright.
        if (link.statement_id, link.stance) not in seen:
            target.evidence.append(link)
        elif link.basis == EXPLICIT:
            for known in target.evidence:
                if (known.statement_id, known.stance) == (link.statement_id, link.stance):
                    known.basis = link.basis


def _unlike(names: list[str]) -> list[str]:
    """The names without those that differ only in case or spacing, in order."""
    kept: dict[str, str] = {}
    for name in names:
        kept.setdefault(normalize_name(name), name)
    return list(kept.values())


def _repoint(work: "Working", moved: Mapping[str, str]) -> "list[EdgeDraft]":
    """The relationships with their ends on the runes that now hold them. One whose ends
    are now the same rune, or that the new type cannot carry, is gone."""
    kept = []
    for edge in work.edges:
        edge.from_key = moved.get(edge.from_key, edge.from_key)
        edge.to_key = moved.get(edge.to_key, edge.to_key)
        if edge.context_key is not None:
            edge.context_key = moved.get(edge.context_key, edge.context_key)
        if edge.from_key == edge.to_key:
            work.drop("within_one_rune")
            continue
        if edge.from_key not in work.pending or edge.to_key not in work.pending:
            work.drop("unknown_endpoint")
            continue
        ends = (
            NodeType(work.pending[edge.from_key].type),
            NodeType(work.pending[edge.to_key].type),
        )
        if not _allowed(edge.type, ends):
            # A belief ABOUT someone, now part of an open question, is a question that
            # INVOLVES them. Nothing else has another form.
            if edge.type != RelationshipType.ABOUT.value or not _allowed(
                RelationshipType.INVOLVES.value, ends
            ):
                work.drop("not_between_these_types")
                continue
            edge.type, edge.attributes = RelationshipType.INVOLVES.value, {}
        kept.append(edge)
    return kept


def _allowed(relationship: str, ends: tuple[NodeType, NodeType]) -> bool:
    allowed_from, allowed_to = ENDPOINTS[RelationshipType(relationship)]
    return ends[0] in allowed_from and ends[1] in allowed_to
