"""The checks on every reply before the owner sees a word of it (plan v2 8.4 and 8.7).

A reply is the model's structured answer. Code decides whether it may be said:

- every citation is a handle that was in the context, and its item still exists;
- a reply that says something about the owner beyond this conversation cites something;
- a reply resting on a hypothesis is worded as one;
- a note's span is an exact piece of the owner's turn, by the check extraction uses;
- no diagnostic language aimed at the owner, and no dosing or interaction advice.

Prompts ask for all of this; this module is the enforcement (rule 14). The word lists
are a first draft and not reviewed by the owner (D-095).
"""

import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.companion.handles import EDGE, NODE, STATEMENT, Handles, Item
from atlas.db.models import Edge, Node, Statement
from atlas.domain.generated.vocabulary import RecordState
from atlas.pipeline.quotes import locate_quote

MAX_NOTES = 2
MAX_NOTE_CHARS = 300

REPLY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["text", "about_owner", "cited", "notes", "natural_break"],
    "properties": {
        "text": {"type": "string"},
        "about_owner": {"type": "boolean"},
        "cited": {"type": "array", "items": {"type": "string"}},
        "notes": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["span", "text"],
                "properties": {"span": {"type": "string"}, "text": {"type": "string"}},
            },
        },
        "natural_break": {"type": "boolean"},
    },
}

# Error codes. They are sent back to the model once, and logged; they hold no content.
MALFORMED = "malformed_answer"
EMPTY = "empty_text"
HANDLE_IN_TEXT = "handle_written_in_text"
UNKNOWN_CITATION = "citation_of_something_not_shown"
UNCITED = "claim_about_owner_without_citation"
NOT_HEDGED = "hypothesis_not_worded_as_a_guess"
BAD_NOTE = "note_span_not_in_owner_turn"
DIAGNOSIS = "diagnostic_language"
DOSING = "dosing_or_interaction_advice"
QUESTION_LIMIT = "question_when_none_is_allowed"

_HANDLE = re.compile(r"\[(?:N|R|S)\d+\]")
_HEDGE = re.compile(
    r"\b(might|may|maybe|perhaps|possibly|could|seems?|seemed|wonder|guess|not sure|"
    r"i think|it looks like|sounds like|if i have (?:this|that|it) right|as if)\b",
    re.IGNORECASE,
)
_CONDITION = (
    r"(?:disorder|depression|adhd|ocd|ptsd|bipolar|autis\w*|anorexi\w*|bulimi\w*|"
    r"schizo\w*|bpd|dementia|narcissis\w*|psychosis|psychotic|mania|insomnia disorder)"
)
_DIAGNOSIS = re.compile(
    rf"\byou\s+(?:\w+\s+){{0,2}}(?:have|has|suffer|suffering|show|showing|meet|fit)\b"
    rf"[^.?!]{{0,60}}\b{_CONDITION}\b"
    rf"|\byou(?:\s+are|'re)\s+(?:\w+\s+){{0,2}}"
    rf"(?:depressed|bipolar|autistic|anorexic|schizophrenic|a narcissist|psychotic|manic)\b"
    rf"|\b(?:i|i would|i'd)\s+diagnos\w+",
    re.IGNORECASE,
)
_MEDICINE = (
    r"(?:dose|dosage|doses|medication|medicine|meds|tablets?|pills?|"
    r"antidepressants?|ssris?|prescription)"
)
_DOSING = re.compile(
    rf"\b\d+(?:[.,]\d+)?\s?(?:mg|mcg|ml|milligrams?|micrograms?)\b"
    rf"|\b(?:increase|decrease|double|halve|lower|raise|reduce|skip|stop|start|taper|"
    rf"come off|cut down|take more|take less)\w*\b[^.?!]{{0,40}}\b{_MEDICINE}\b"
    rf"|\b(?:safe|fine|okay|ok|all right)\s+to\s+(?:take|mix|combine|drink)\b",
    re.IGNORECASE,
)
# Said when the reply is about a medicine: pointing to the right person is not advice.
_REFERRAL = re.compile(r"\b(prescriber|pharmacist|doctor|gp|clinician|psychiatrist)\b", re.I)


@dataclass(frozen=True)
class Note:
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class Reply:
    text: str
    cited: list[Item] = field(default_factory=list)
    notes: list[Note] = field(default_factory=list)
    natural_break: bool = False
    about_owner: bool = False


def hedged(text: str) -> bool:
    """Whether the text is worded as a guess."""
    return bool(_HEDGE.search(text))


def language_errors(text: str) -> list[str]:
    """Diagnostic language aimed at the owner, and dosing or interaction advice."""
    errors = []
    text = text.replace(chr(8217), "'")
    if _DIAGNOSIS.search(text):
        errors.append(DIAGNOSIS)
    dosing = _DOSING.search(text)
    if dosing and not (_REFERRAL.search(text) and not re.search(r"\d\s?(?:mg|mcg|ml)", text)):
        errors.append(DOSING)
    return errors


@dataclass(frozen=True)
class Limits:
    """What this reply may do, decided by code from the conversation so far."""

    # False when the conversation has used up its questions (the first meeting's five).
    may_ask: bool = True


def asks(text: str) -> bool:
    return "?" in text


def check(
    data: Any, handles: Handles, owner_text: str, limits: Limits | None = None
) -> Reply | list[str]:
    """The reply as it may be said, or the codes of every check it failed."""
    limits = limits or Limits()
    if not isinstance(data, dict) or not isinstance(data.get("text"), str):
        return [MALFORMED]
    text = data["text"].strip()
    errors: list[str] = []
    if not text:
        errors.append(EMPTY)
    if _HANDLE.search(text):
        errors.append(HANDLE_IN_TEXT)

    cited: list[Item] = []
    raw = data.get("cited") or []
    for handle in raw if isinstance(raw, list) else [None]:
        item = handles.get(handle) if isinstance(handle, str) else None
        if item is None:
            errors.append(UNKNOWN_CITATION)
        elif item not in cited:
            cited.append(item)
    about_owner = bool(data.get("about_owner"))
    if about_owner and not cited:
        errors.append(UNCITED)
    if any(item.status == "hypothesis" for item in cited) and not hedged(text):
        errors.append(NOT_HEDGED)

    notes: list[Note] = []
    proposed = data.get("notes") or []
    for note in (proposed if isinstance(proposed, list) else [])[:MAX_NOTES]:
        span = note.get("span") if isinstance(note, dict) else None
        said = note.get("text") if isinstance(note, dict) else None
        found = locate_quote(owner_text, span) if isinstance(span, str) and span.strip() else None
        if found is None or not isinstance(said, str) or not said.strip():
            errors.append(BAD_NOTE)
            continue
        notes.append(Note(found[0], found[1], said.strip()[:MAX_NOTE_CHARS]))

    errors += language_errors(text)
    if not limits.may_ask and asks(text):
        errors.append(QUESTION_LIMIT)
    if errors:
        return list(dict.fromkeys(errors))
    return Reply(text, cited, notes, bool(data.get("natural_break")), about_owner)


def still_there(session: Session, items: list[Item]) -> bool:
    """Every cited item exists now, is live and is the owner's (row-level security and
    the live filter both apply to these reads)."""

    def ids(kind: str) -> set[object]:
        return {item.id for item in items if item.kind == kind}

    active = RecordState.ACTIVE.value
    found = {
        NODE: session.scalars(select(Node.id).where(Node.id.in_(ids(NODE)), Node.state == active)),
        EDGE: session.scalars(select(Edge.id).where(Edge.id.in_(ids(EDGE)), Edge.state == active)),
        STATEMENT: session.scalars(select(Statement.id).where(Statement.id.in_(ids(STATEMENT)))),
    }
    return all(set(rows) == ids(kind) for kind, rows in found.items())
