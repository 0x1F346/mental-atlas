"""A practice written from what is live in the atlas this week (M24-T3; plan v2
section 9.7).

A model is shown the names of a few things the atlas has seen lately and writes one
short script. Only live, committed items are shown: what the owner rejected in review
or has deleted is never given to the model (rules 18 and 19). The job reads the atlas
and writes none of it.

A prompt is not the enforcement. Code keeps a script only when

- it cites at least one item, and every handle it cites is one that was shown;
- no handle is written in its text;
- it carries no diagnostic language and no dosing advice (the checks Ljós's replies
  go through);
- it makes no claim about what it does, asks for no held or fast breathing, names no
  condition and uses no clinical term, and says nothing about substances;
- it has a sensible number of steps of a sensible length.

A script that fails is not stored. One that passes is a draft: it cannot be used
until the owner has read it and kept it.
"""

import datetime
import re
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.companion import guard
from atlas.db.models import Job, Practice, Run
from atlas.domain.generated.vocabulary import VOCABULARY_VERSION, NodeType
from atlas.graph.store import GraphNode, GraphStore, load_graph
from atlas.pipeline import queue
from atlas.practices import library
from atlas.practices.errors import PracticeError
from atlas.practices.prompts import load_prompt, prompt_version
from atlas.providers.base import ExtractionModel, TextBlock, ToolCall
from atlas.settings import Settings

ACTION = "generate_practice"
RUN_KIND = "practice.generate"
GENERATE_VERSION = 1
PROMPT, PROMPT_VERSION = "practice_script", 1
PURPOSE = "practice_script"
MAX_TOKENS = 1500
# What the atlas has seen in this many days is "this week"; with nothing there, the
# wider window is looked at once.
WEEK = datetime.timedelta(days=7)
WIDER = datetime.timedelta(days=30)
MAX_SHOWN = 20
MAX_DRAFTS = 3
MIN_STEPS, MAX_STEPS = 3, 12
MAX_STEP_CHARS = 500
MAX_MINUTES = 30
# What a quiet practice can sit beside. People, groups and events are not shown.
SHOWN_TYPES = (
    NodeType.FEELING.value,
    NodeType.SENSATION.value,
    NodeType.NEED.value,
    NodeType.SITUATION.value,
    NodeType.BELIEF.value,
    NodeType.BEHAVIOUR.value,
    NodeType.VALUE.value,
)
# Why a script was not kept. Codes only; safe to log.
NO_STEPS = "no_steps"
TOO_MANY_STEPS = "too_many_steps"
STEP_TOO_LONG = "step_too_long"
NO_TITLE = "no_title"
NO_CITATION = "no_citation"
UNKNOWN_CITATION = "citation_of_something_not_shown"
HANDLE_IN_TEXT = "handle_written_in_text"
CLAIM = "claims_an_effect"
UNSAFE_BREATHING = "breath_held_or_forced"
SUBSTANCE = "speaks_of_a_substance"
CLINICAL = "clinical_term"

TOOL: dict[str, Any] = {
    "name": "practice_script",
    "description": "Give one short practice as ordered steps, with what it was written around.",
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["title", "kind", "minutes", "steps", "cites"],
        "properties": {
            "title": {"type": "string"},
            "kind": {"type": "string", "enum": list(library.KINDS)},
            "minutes": {"type": "integer"},
            "steps": {"type": "array", "items": {"type": "string"}},
            "cites": {
                "type": "array",
                "items": {"type": "string", "description": "A handle such as N3."},
            },
        },
    },
}
_HANDLE = re.compile(r"\[?\bN\d+\b\]?")
_CLAIM = re.compile(
    r"\b(cures?|heals?|healing|treats?|treatment|fix(?:es)?|proven|guaranteed?"
    r"|will (?:make|help|release|calm|relieve|reduce|stop|take away)"
    r"|releases? (?:the |your )?(?:trauma|tension|anxiety))\b",
    re.IGNORECASE,
)
_BREATH = re.compile(
    r"\b(hold(?:ing)? (?:your|the|that) breath|hold (?:it|the air) (?:in|for)"
    r"|breath[- ]hold|as fast as (?:you can|possible)|rapid(?:ly)? breath|breathe (?:rapidly|fast)"
    r"|hyperventilat\w*|until you (?:feel )?(?:dizzy|tingl\w*|light-?headed))\b",
    re.IGNORECASE,
)
_SUBSTANCE = re.compile(
    r"\b(alcohol|wine|beer|cannabis|weed|psilocybin|mushrooms?|lsd|mdma|ketamine|microdos\w*"
    r"|pills?|tablets?|medication|medicine|supplements?|caffeine|nicotine)\b",
    re.IGNORECASE,
)


# A script names no condition at all, whoever is said to have it. Stricter than the
# check on Ljós's replies, which lets a reported diagnosis through.
_CLINICAL = re.compile(
    r"\b(disorders?|diagnos\w*|symptoms?|syndrome|clinical(?:ly)?|patholog\w*|ptsd|adhd|ocd"
    r"|bipolar|borderline|depressi(?:on|ve)|trauma(?:s|tic|tised|tized)?|panic attacks?"
    r"|dissociat\w*|psychos[ie]s|psychotic|mani[ac]|therap(?:y|eutic) for)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Shown:
    """One atlas item as the model is shown it."""

    handle: str
    id: uuid.UUID
    type: str
    name: str


@dataclass(frozen=True)
class Script:
    title: str
    kind: str
    minutes: int
    steps: tuple[str, ...]
    cited: tuple[uuid.UUID, ...]


@dataclass(frozen=True)
class Written:
    script: Script | None
    # Why the script was not kept, as codes.
    refused: list[str]
    model: str | None = None


def _recent(node: GraphNode, since: datetime.datetime) -> bool:
    return node.last_seen_at is not None and node.last_seen_at >= since


def shown_items(graph: GraphStore, now: datetime.datetime) -> list[Shown]:
    """What the atlas has seen lately, most recent first: this week, or with nothing
    there, the last thirty days."""
    nodes = [n for n in graph.nodes() if n.type in SHOWN_TYPES and not n.is_system]
    for window in (WEEK, WIDER):
        found = [n for n in nodes if _recent(n, now - window)]
        if found:
            break
    else:
        return []
    found.sort(key=lambda n: (n.last_seen_at or now, n.evidence_count, str(n.id)), reverse=True)
    return [
        Shown(f"N{place}", n.id, n.type, n.name)
        for place, n in enumerate(found[:MAX_SHOWN], start=1)
    ]


def describe(shown: list[Shown]) -> str:
    return "\n".join(f"[{s.handle}] {s.type}: {s.name}" for s in shown)


def text_errors(text: str) -> list[str]:
    """What is wrong with one piece of a script, as codes."""
    errors = list(guard.language_errors(text))
    if _HANDLE.search(text):
        errors.append(HANDLE_IN_TEXT)
    if _CLAIM.search(text):
        errors.append(CLAIM)
    if _BREATH.search(text):
        errors.append(UNSAFE_BREATHING)
    if _SUBSTANCE.search(text):
        errors.append(SUBSTANCE)
    if _CLINICAL.search(text):
        errors.append(CLINICAL)
    return errors


def check(answer: object, shown: list[Shown]) -> Written:
    """Keep a model's script only when it passes every rule above."""
    by_handle = {s.handle: s for s in shown}
    data = answer if isinstance(answer, dict) else {}
    raw_steps = data.get("steps")
    steps = [
        " ".join(str(step).split())
        for step in (raw_steps if isinstance(raw_steps, list) else [])
        if str(step).strip()
    ]
    title = " ".join(str(data.get("title") or "").split())[: library.MAX_TITLE_CHARS]
    cites = data.get("cites")
    handles = [str(c).strip().strip("[]").upper() for c in cites] if isinstance(cites, list) else []
    refused: list[str] = []
    if len(steps) < MIN_STEPS:
        refused.append(NO_STEPS)
    if len(steps) > MAX_STEPS:
        refused.append(TOO_MANY_STEPS)
    if any(len(step) > MAX_STEP_CHARS for step in steps):
        refused.append(STEP_TOO_LONG)
    if not title:
        refused.append(NO_TITLE)
    if not handles:
        refused.append(NO_CITATION)
    elif any(handle not in by_handle for handle in handles):
        refused.append(UNKNOWN_CITATION)
    for text in (title, *steps):
        refused += text_errors(text)
    if refused:
        return Written(None, list(dict.fromkeys(refused)))
    kind = str(data.get("kind") or "")
    minutes = data.get("minutes")
    return Written(
        Script(
            title=title,
            kind=kind if kind in library.KINDS else "other",
            minutes=min(max(minutes, 1), MAX_MINUTES) if isinstance(minutes, int) else 5,
            steps=tuple(steps),
            cited=tuple(dict.fromkeys(by_handle[h].id for h in handles)),
        ),
        [],
    )


def write(
    graph: GraphStore, model: ExtractionModel, settings: Settings, now: datetime.datetime
) -> Written:
    """Ask the model for one script. With nothing to show, no call is made."""
    shown = shown_items(graph, now)
    if not shown:
        return Written(None, [])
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
    written = check(result.data, shown)
    return Written(written.script, written.refused, result.model)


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
    """Whether a script is waiting to be written or being written."""
    return session.scalar(_jobs(("queued", "running")).limit(1)) is not None


def drafts(session: Session) -> int:
    return (
        session.scalar(
            select(func.count()).select_from(Practice).where(Practice.status == library.DRAFT)
        )
        or 0
    )


def enqueue(session: Session, user_id: uuid.UUID) -> bool:
    """Queue one script, at the owner's asking. Returns False when one is already on
    its way. Refused while enough drafts wait to be read."""
    if drafts(session) >= MAX_DRAFTS:
        raise PracticeError(
            "too_many_drafts", "Read the drafts that are waiting before asking for another.", 409
        )
    if pending(session):
        return False
    queue.enqueue_item(session, user_id, {"action": ACTION})
    return True


def run(session: Session, user_id: uuid.UUID, model: ExtractionModel, settings: Settings) -> Run:
    """Write one draft from the atlas as it is now. Worker only. The run is kept
    whether or not a script was; its counts say which."""
    this = Run(
        user_id=user_id,
        source_id=None,
        kind=RUN_KIND,
        pipeline_version=GENERATE_VERSION,
        schema_version=VOCABULARY_VERSION,
    )
    session.add(this)
    session.flush()
    now = session.scalar(select(func.now())) or datetime.datetime.now(datetime.UTC)
    written = write(load_graph(session), model, settings, now)
    stored = 0
    if written.script is not None and drafts(session) < MAX_DRAFTS:
        script = written.script
        session.add(
            Practice(
                user_id=user_id,
                kind=script.kind,
                title=script.title,
                origin=library.GENERATED,
                script="\n\n".join(script.steps),
                minutes=script.minutes,
                run_id=this.id,
                status=library.DRAFT,
                cited=[str(item) for item in script.cited],
            )
        )
        stored = 1
    this.model = written.model
    this.prompt_version = version() if written.model else None
    this.status = "succeeded"
    this.finished_at = now
    this.usage = {"stored": stored, "refused": len(written.refused)}
    # The codes, never the words.
    this.raw_output = {"refused": written.refused} if written.refused else None
    session.flush()
    return this


def last_outcome(session: Session) -> str | None:
    """What became of the latest asking: `written`, `refused` (a script came and was
    not kept) or `nothing` (the atlas had nothing recent to write around)."""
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
        return "written"
    return "refused" if usage.get("refused") else "nothing"
