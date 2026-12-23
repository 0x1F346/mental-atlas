"""Recommendations (M27-T3; plan v2 section 9.10): "a worker job proposes titles with
the atlas items that prompted each one. Each is checked against a web search before it
is shown, so that no invented title appears."

A model is shown the names of things that keep coming up in the atlas and proposes a
few titles. Only live, committed items are shown (rules 18 and 19). The job reads the
atlas and writes none of it. A prompt is not the enforcement. Code keeps a proposal
only when

- it has a title and a creator, and a kind the library knows;
- it cites at least one item, and every handle it cites is one that was shown;
- its reason writes no handle, carries no diagnostic language and no dosing advice
  (the checks Ljós's replies go through), and claims no effect;
- the library does not hold it already, and it was not suggested before (a title the
  owner dismissed does not come back);
- **the title search finds it.** The search is given the kind, the title and the
  creator and nothing else: never a reason, never an atlas item (plan v2 section 13).
  A title that is not found is dropped. When the search cannot be asked at all,
  nothing is kept: a title that was not checked is never shown.

What is kept is stored under the job's run and goes with it.
"""

import datetime
import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.companion import guard
from atlas.db.models import Job, LibraryItem, Recommendation, Run
from atlas.domain.generated.vocabulary import VOCABULARY_VERSION, NodeType
from atlas.graph.store import GraphStore, load_graph
from atlas.library import limits
from atlas.library.errors import LibraryError
from atlas.library.prompts import load_prompt, prompt_version
from atlas.pipeline import queue
from atlas.providers.base import (
    ExtractionModel,
    NoTitleSearch,
    TextBlock,
    TitleQuery,
    TitleSearch,
    TitleSearchFailed,
    ToolCall,
)
from atlas.settings import Settings

ACTION = "recommend_titles"
RUN_KIND = "library.recommend"
RECOMMEND_VERSION = 1
PROMPT, PROMPT_VERSION = "recommendations", 1
PURPOSE = "recommendations"
MAX_TOKENS = 1500
MAX_SHOWN = 24
MAX_PROPOSED = 5
# No more than this many wait for the owner at once.
MAX_NEW = 8
MAX_REASON_CHARS = 300
# What a title can speak to. People, groups and events are not shown.
SHOWN_TYPES = (
    NodeType.FEELING.value,
    NodeType.BELIEF.value,
    NodeType.NEED.value,
    NodeType.VALUE.value,
    NodeType.GOAL.value,
    NodeType.SITUATION.value,
    NodeType.BEHAVIOUR.value,
)
NEW, SAVED, DISMISSED = "new", "saved", "dismissed"
# Why a proposal was not kept. Codes only; safe to log.
NO_TITLE = "no_title"
NO_CREATOR = "no_creator"
NO_REASON = "no_reason"
REASON_TOO_LONG = "reason_too_long"
NO_CITATION = "no_citation"
UNKNOWN_CITATION = "citation_of_something_not_shown"
HANDLE_IN_TEXT = "handle_written_in_text"
CLAIM = "claims_an_effect"
KNOWN_ALREADY = "known_already"
NOT_FOUND = "title_not_found"
NOT_CHECKED = "title_search_unavailable"

TOOL: dict[str, Any] = {
    "name": "recommendations",
    "description": "Suggest a few published titles, each with what prompted it.",
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["suggestions"],
        "properties": {
            "suggestions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["kind", "title", "creator", "reason", "cites"],
                    "properties": {
                        "kind": {"type": "string", "enum": list(limits.KINDS)},
                        "title": {"type": "string"},
                        "creator": {"type": "string"},
                        "reason": {"type": "string"},
                        "cites": {
                            "type": "array",
                            "items": {"type": "string", "description": "A handle such as N3."},
                        },
                    },
                },
            }
        },
    },
}
_HANDLE = re.compile(r"\[?\bN\d+\b\]?")
_CLAIM = re.compile(
    r"\b(cures?|heals?|treats?|fix(?:es)?|proven|guaranteed?"
    r"|will (?:make|help|release|calm|relieve|reduce|stop|take away|change|teach)"
    r"|(?:can|could|should|might) help you)\b",
    re.IGNORECASE,
)
_WORD = re.compile(r"[^\w]+")


@dataclass(frozen=True)
class Shown:
    """One atlas item as the model is shown it."""

    handle: str
    id: uuid.UUID
    type: str
    name: str


@dataclass(frozen=True)
class Proposal:
    kind: str
    title: str
    creator: str
    reason: str
    cited: tuple[uuid.UUID, ...]


@dataclass
class Outcome:
    kept: list[Proposal] = field(default_factory=list)
    # Why each proposal that was not kept was dropped, as codes.
    refused: list[str] = field(default_factory=list)
    model: str | None = None


def identity(title: str, creator: str) -> tuple[str, str]:
    """A title and its creator, as compared: case, spacing and punctuation aside."""
    return (
        _WORD.sub(" ", title).strip().casefold(),
        _WORD.sub(" ", creator).strip().casefold(),
    )


def shown_items(graph: GraphStore) -> list[Shown]:
    """What keeps coming up: the items with the most behind them, then the latest."""
    nodes = [n for n in graph.nodes() if n.type in SHOWN_TYPES and not n.is_system]
    floor = datetime.datetime.min.replace(tzinfo=datetime.UTC)
    nodes.sort(key=lambda n: (n.evidence_count, n.last_seen_at or floor, str(n.id)), reverse=True)
    return [
        Shown(f"N{place}", n.id, n.type, n.name) for place, n in enumerate(nodes[:MAX_SHOWN], 1)
    ]


def describe(shown: list[Shown]) -> str:
    return "\n".join(f"[{s.handle}] {s.type}: {s.name}" for s in shown)


def reason_errors(text: str) -> list[str]:
    errors = list(guard.language_errors(text))
    if _HANDLE.search(text):
        errors.append(HANDLE_IN_TEXT)
    if _CLAIM.search(text):
        errors.append(CLAIM)
    return errors


def check_one(item: object, shown: list[Shown]) -> tuple[Proposal | None, list[str]]:
    """Keep one proposal only when its own words pass. The lookup comes after."""
    by_handle = {s.handle: s for s in shown}
    data = item if isinstance(item, dict) else {}
    title = " ".join(str(data.get("title") or "").split())
    creator = " ".join(str(data.get("creator") or "").split())
    reason = " ".join(str(data.get("reason") or "").split())
    cites = data.get("cites")
    handles = [str(c).strip().strip("[]").upper() for c in cites] if isinstance(cites, list) else []
    refused: list[str] = []
    if not title or len(title) > limits.MAX_TITLE_CHARS:
        refused.append(NO_TITLE)
    if not creator or len(creator) > limits.MAX_CREATOR_CHARS:
        refused.append(NO_CREATOR)
    if not reason:
        refused.append(NO_REASON)
    if len(reason) > MAX_REASON_CHARS:
        refused.append(REASON_TOO_LONG)
    if not handles:
        refused.append(NO_CITATION)
    elif any(handle not in by_handle for handle in handles):
        refused.append(UNKNOWN_CITATION)
    for text in (title, creator, reason):
        refused += reason_errors(text)
    if refused:
        return None, list(dict.fromkeys(refused))
    kind = str(data.get("kind") or "")
    return (
        Proposal(
            kind=kind if kind in limits.KINDS else "other",
            title=title,
            creator=creator,
            reason=reason,
            cited=tuple(dict.fromkeys(by_handle[h].id for h in handles)),
        ),
        [],
    )


def propose(
    graph: GraphStore,
    model: ExtractionModel,
    titles: TitleSearch,
    settings: Settings,
    known: set[tuple[str, str]],
) -> Outcome:
    """Ask the model for titles and keep those that pass every rule above. With
    nothing to show, no call is made."""
    shown = shown_items(graph)
    outcome = Outcome()
    if not shown:
        return outcome
    if isinstance(titles, NoTitleSearch):
        # No title could be looked up, so none could be kept: the model is not asked
        # (and not paid) for titles that would all be dropped.
        outcome.refused.append(NOT_CHECKED)
        return outcome
    result = model.call(
        ToolCall(
            settings.insight_model or settings.extraction_model,
            [TextBlock(load_prompt(PROMPT, PROMPT_VERSION))],
            [TextBlock(describe(shown))],
            TOOL,
            max_tokens=MAX_TOKENS,
            purpose=PURPOSE,
            fallbacks=settings.extraction_fallbacks,
            context={"shown": [{"handle": s.handle, "type": s.type} for s in shown]},
        )
    )
    outcome.model = result.model
    data = result.data if isinstance(result.data, dict) else {}
    proposed = data.get("suggestions")
    seen = set(known)
    for item in (proposed if isinstance(proposed, list) else [])[:MAX_PROPOSED]:
        proposal, refused = check_one(item, shown)
        if proposal is None:
            outcome.refused += refused
            continue
        key = identity(proposal.title, proposal.creator)
        # A library item with no creator given stands for that title by anyone.
        if key in seen or (key[0], "") in seen:
            outcome.refused.append(KNOWN_ALREADY)
            continue
        seen.add(key)
        # The lookup is given the title and who made it. Nothing of the owner's.
        try:
            found = titles.exists(TitleQuery(proposal.kind, proposal.title, proposal.creator))
        except TitleSearchFailed:
            outcome.refused.append(NOT_CHECKED)
            continue
        if not found:
            outcome.refused.append(NOT_FOUND)
            continue
        outcome.kept.append(proposal)
    return outcome


def _now(session: Session) -> datetime.datetime:
    now: datetime.datetime | None = session.scalar(select(func.now()))
    assert now is not None
    return now


def version() -> str:
    return prompt_version(PROMPT, PROMPT_VERSION)


# --- The job ---


def _jobs(statuses: tuple[str, ...]) -> Any:
    return select(Job.id).where(
        Job.stage == queue.ITEM_STAGE,
        Job.status.in_(statuses),
        Job.payload["action"].astext == ACTION,
    )


def pending(session: Session) -> bool:
    """Whether suggestions are waiting to be made or being made."""
    return session.scalar(_jobs(("queued", "running")).limit(1)) is not None


def shows(row: Recommendation, graph: GraphStore) -> bool:
    """Whether a suggestion may be shown: everything that prompted it is still in the
    atlas. With one of them deleted its reason may speak of what is gone (rule 19)."""
    cited = cited_ids(row)
    return bool(cited) and all(graph.node(node_id) is not None for node_id in cited)


def waiting(session: Session) -> int:
    """How many suggestions the owner can see and has not answered. One that is hidden
    does not count: there is nothing on screen to save or dismiss."""
    graph = load_graph(session)
    return sum(shows(row, graph) for row in listing(session))


def known(session: Session) -> set[tuple[str, str]]:
    """What the library holds and what was suggested before, whatever became of it."""
    found = {
        identity(title, creator)
        for title, creator in session.execute(select(LibraryItem.title, LibraryItem.creator))
    }
    found |= {
        identity(title, creator)
        for title, creator in session.execute(select(Recommendation.title, Recommendation.creator))
    }
    return found


def enqueue(session: Session, user_id: uuid.UUID) -> bool:
    """Queue one asking, at the owner's word. Returns False when one is already on its
    way. Refused while enough suggestions wait to be looked at."""
    if waiting(session) >= MAX_NEW:
        raise LibraryError(
            "too_many_waiting", "Save or dismiss the suggestions that are waiting first.", 409
        )
    if pending(session):
        return False
    queue.enqueue_item(session, user_id, {"action": ACTION})
    return True


def run(
    session: Session,
    user_id: uuid.UUID,
    model: ExtractionModel,
    titles: TitleSearch,
    settings: Settings,
) -> Run:
    """Propose titles from the atlas as it is now, and store those that were found.
    Worker only. The run is kept whether or not anything was; its counts say which."""
    this = Run(
        user_id=user_id,
        source_id=None,
        kind=RUN_KIND,
        pipeline_version=RECOMMEND_VERSION,
        schema_version=VOCABULARY_VERSION,
    )
    session.add(this)
    session.flush()
    outcome = propose(load_graph(session), model, titles, settings, known(session))
    room = max(0, MAX_NEW - waiting(session))
    stored = 0
    for proposal in outcome.kept[:room]:
        session.add(
            Recommendation(
                user_id=user_id,
                kind=proposal.kind,
                title=proposal.title,
                creator=proposal.creator,
                reason=proposal.reason,
                cited_node_ids=[str(item) for item in proposal.cited],
                state=NEW,
                run_id=this.id,
            )
        )
        stored += 1
    this.model = outcome.model
    this.prompt_version = version() if outcome.model else None
    this.status = "succeeded"
    this.finished_at = _now(session)
    this.usage = {
        "stored": stored,
        "refused": len(outcome.refused),
        "not_found": outcome.refused.count(NOT_FOUND),
        "not_checked": outcome.refused.count(NOT_CHECKED),
    }
    # The codes, never the words.
    this.raw_output = {"refused": outcome.refused} if outcome.refused else None
    session.flush()
    return this


def last_outcome(session: Session) -> str | None:
    """What became of the latest asking: `suggested`, `unchecked` (titles came and
    could not be looked up), `refused` (titles came and none was kept) or `nothing`
    (the atlas had nothing to go on)."""
    last = session.scalars(
        select(Run)
        .where(Run.kind == RUN_KIND)
        .order_by(Run.created_at.desc(), Run.id.desc())
        .limit(1)
    ).first()
    if last is None:
        return None
    usage = last.usage or {}
    if usage.get("stored"):
        return "suggested"
    if usage.get("not_checked"):
        return "unchecked"
    return "refused" if usage.get("refused") else "nothing"


# --- The owner's verdict -------------------------------------------------------------


def get(session: Session, recommendation_id: uuid.UUID) -> Recommendation:
    row = session.get(Recommendation, recommendation_id)
    if row is None:
        raise LibraryError("recommendation_not_found", "No such suggestion.", status=404)
    return row


def listing(session: Session) -> list[Recommendation]:
    """The suggestions waiting for the owner, the newest first."""
    return list(
        session.scalars(
            select(Recommendation)
            .where(Recommendation.state == NEW)
            .order_by(Recommendation.created_at.desc(), Recommendation.id)
        )
    )


def cited_ids(row: Recommendation) -> list[uuid.UUID]:
    found: list[uuid.UUID] = []
    for value in row.cited_node_ids or []:
        try:
            found.append(uuid.UUID(str(value)))
        except ValueError:
            continue
    return found


def save(session: Session, row: Recommendation) -> LibraryItem:
    """The owner keeps a suggestion: it becomes an item they want, and is theirs from
    then on."""
    # Loaded here: the shelf brings the pipeline's source code with it, and the worker
    # loads this module while the pipeline is still loading.
    from atlas.library import shelf

    if row.state != NEW:
        raise LibraryError("already_decided", "That suggestion was already answered.", 409)
    item = shelf.create(
        session, row.user_id, kind=row.kind, title=row.title, creator=row.creator, state=shelf.WANT
    )
    row.state = SAVED
    row.library_item_id = item.id
    row.decided_at = _now(session)
    session.flush()
    return item


def dismiss(session: Session, row: Recommendation) -> None:
    """The owner passes on a suggestion. It is kept, so the title is not offered again."""
    if row.state != NEW:
        raise LibraryError("already_decided", "That suggestion was already answered.", 409)
    row.state = DISMISSED
    row.decided_at = _now(session)
    session.flush()
