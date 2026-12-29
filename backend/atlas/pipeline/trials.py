"""Trials: run one source again with a chosen set of models, compare, and keep one
(M6F-T13, D-083).

A trial runs the statements and concepts stages from the segments already stored, so
every trial of a source reads the same input. It writes nothing to the atlas and nothing
to review: only its own runs, and the call rows that record what it cost. "Use this
result" copies a trial's two runs in as the source's own, in place of extracting again.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from atlas.db import atlas_store
from atlas.db.live import with_trials
from atlas.db.models import Node, ProviderCall, Run, Segment, Source, Trial
from atlas.domain import costs
from atlas.domain.generated.vocabulary import SourceKind, SourceStatus
from atlas.domain.text import normalize_name
from atlas.pipeline import models as model_choice
from atlas.pipeline import queue
from atlas.pipeline.review import carry_forward, reviewing, to_decide
from atlas.pipeline.sources import STAGE_ORDER, is_settled, is_test_data
from atlas.pipeline.stages import STATUS_DURING, Stage
from atlas.review.edits import kept_drafts
from atlas.settings import Settings

TRIAL_STAGES = (Stage.STATEMENTS, Stage.CONCEPTS)
# Which model slot pays for each kind of call.
SLOT_OF_PURPOSE = {
    "statements": "statements",
    "statements_repair": "statements",
    "concepts": "concepts",
    "concepts_repair": "concepts",
    "concepts_group": "concepts",
    "match_decision": "match",
}
MAX_LABEL = 80


class TrialRefused(Exception):
    """A trial cannot be started, used or compared as asked. `code` is safe to show."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def start(
    session: Session,
    settings: Settings,
    source: Source,
    choice: dict[str, Any] | None,
    label: str | None = None,
) -> Trial:
    """Queue a trial of `source` with the given models; slots left out take the defaults."""
    if is_test_data(source):
        raise TrialRefused("nothing_to_extract", "Test data is not extracted by a model.")
    has_segments = session.scalar(
        select(func.count()).select_from(Segment).where(Segment.source_id == source.id)
    )
    if not has_segments:
        raise TrialRefused("no_transcript", "This source has no transcript yet.")
    cleaned = model_choice.validate_choice(settings, choice)
    resolved = model_choice.chosen(settings, cleaned).as_choice()
    trial = Trial(
        user_id=source.user_id,
        source_id=source.id,
        label=(label or "").strip()[:MAX_LABEL] or None,
        models=resolved,
    )
    session.add(trial)
    session.flush()
    queue.enqueue(
        session,
        source.user_id,
        source.id,
        Stage.STATEMENTS,
        payload={queue.TRIAL_KEY: str(trial.id)},
    )
    return trial


def remove(session: Session, trial: Trial) -> None:
    """Delete a trial and its runs. What it cost stays in the source's total."""
    queue.cancel_trial(session, trial.id)
    session.execute(delete(Trial).where(Trial.id == trial.id))


def runs_of(session: Session, trial_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, list[Run]]:
    """Each trial's runs, oldest first."""
    ids = list(trial_ids)
    found: dict[uuid.UUID, list[Run]] = {trial_id: [] for trial_id in ids}
    if not ids:
        return found
    for run in session.scalars(
        with_trials(select(Run).where(Run.trial_id.in_(ids))).order_by(Run.started_at, Run.id)
    ):
        assert run.trial_id is not None
        found[run.trial_id].append(run)
    return found


def _output(runs: list[Run], stage: Stage) -> dict[str, Any] | None:
    """The output of a trial's last successful run of a stage."""
    for run in reversed(runs):
        if run.kind == stage.value and run.status == "succeeded" and run.raw_output:
            return run.raw_output
    return None


# --- What a trial would cost ------------------------------------------------------


@dataclass
class Estimate:
    """A rough cost for a trial, from what the source's last extraction used."""

    cost_usd: float | None  # None when there is no earlier run to go by.
    unpriced: list[str] = field(default_factory=list)


def estimate(
    session: Session, settings: Settings, source: Source, choice: dict[str, Any] | None
) -> Estimate:
    """Price the token counts of the source's last statements and concepts runs at the
    chosen models' rates. Another model reads and writes a different number of tokens,
    so this is a guide, not a quote."""
    chosen = model_choice.chosen(settings, model_choice.validate_choice(settings, choice))
    latest: dict[str, uuid.UUID] = {}
    for run_id, kind in session.execute(
        select(Run.id, Run.kind)
        .where(Run.source_id == source.id, Run.kind.in_([s.value for s in TRIAL_STAGES]))
        .order_by(Run.started_at, Run.id)
    ):
        latest[kind] = run_id
    if len(latest) < len(TRIAL_STAGES):
        return Estimate(None)
    calls = list(
        session.scalars(select(ProviderCall).where(ProviderCall.run_id.in_(latest.values())))
    )
    priced = [call for call in calls if call.purpose in SLOT_OF_PURPOSE]
    if not priced:
        return Estimate(None)
    total, unpriced = 0.0, set()
    for call in priced:
        model = str(getattr(chosen, SLOT_OF_PURPOSE[call.purpose]))
        rates = settings.prices.get(model)
        if rates is None:
            unpriced.add(model)
            continue
        total += (
            call.input_tokens * rates.get("input", 0.0)
            + call.output_tokens * rates.get("output", 0.0)
            # A trial's first call writes the cache again; price what was read as written.
            + call.cache_read_tokens * rates.get("cache_write", rates.get("input", 0.0))
            + call.cache_write_tokens * rates.get("cache_write", rates.get("input", 0.0))
        ) / costs.MILLION
    return Estimate(round(total, 4), sorted(unpriced))


# --- What a trial found -------------------------------------------------------------


def _tally(values: Iterable[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))


def counts(runs: list[Run]) -> dict[str, Any]:
    """Numbers only: how much a trial found, of what kind, and what was dropped."""
    statements = (_output(runs, Stage.STATEMENTS) or {}).get("statements", [])
    concepts_out = _output(runs, Stage.CONCEPTS) or {}
    proposal = concepts_out.get("proposal", {})
    nodes = [n for n in proposal.get("nodes", []) if n.get("evidence")]
    dropped: dict[str, int] = {}
    for run in runs:
        for code, count in ((run.raw_output or {}).get("counts", {}).get("dropped") or {}).items():
            dropped[code] = dropped.get(code, 0) + int(count)
    return {
        "statements": len(statements),
        "statements_by_kind": _tally(str(s.get("kind")) for s in statements),
        "concepts": len(nodes),
        "concepts_by_type": _tally(str(n.get("type")) for n in nodes),
        "new_concepts": sum(1 for n in nodes if n.get("is_new")),
        "matched_concepts": sum(1 for n in nodes if not n.get("is_new")),
        "relationships": len(proposal.get("edges", [])),
        "dropped": dict(sorted(dropped.items())),
    }


# --- Two trials side by side ------------------------------------------------------


def _same_statement(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Two drafts are the same statement when their quotes share most of a segment span."""
    if a["segment_id"] != b["segment_id"]:
        return False
    overlap = min(a["quote_end"], b["quote_end"]) - max(a["quote_start"], b["quote_start"])
    shorter = min(a["quote_end"] - a["quote_start"], b["quote_end"] - b["quote_start"])
    return bool(shorter > 0 and overlap >= 0.5 * shorter)


def _concept_names(node: dict[str, Any]) -> set[str]:
    names = [node.get("name"), *node.get("names", [])]
    return {normalize_name(str(name)) for name in names if name}


def _same_concept(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Two proposed concepts are the same when they are one existing concept, or share a
    type and a name."""
    if not a.get("is_new") and not b.get("is_new"):
        return bool(a.get("node_id") == b.get("node_id"))
    return a.get("type") == b.get("type") and bool(_concept_names(a) & _concept_names(b))


def _split[T](left: list[T], right: list[T], same: Any) -> tuple[int, list[T], list[T]]:
    """How many items both sides have, and what only one side has."""
    unmatched = list(right)
    only_left: list[T] = []
    both = 0
    for item in left:
        match = next((other for other in unmatched if same(item, other)), None)
        if match is None:
            only_left.append(item)
        else:
            unmatched.remove(match)
            both += 1
    return both, only_left, unmatched


def compare(first: list[Run], second: list[Run]) -> dict[str, Any]:
    """What two trials both found and what only one of them found.

    The result holds statement text and concept names: it is shown to the owner and
    never logged.
    """
    a_statements = (_output(first, Stage.STATEMENTS) or {}).get("statements", [])
    b_statements = (_output(second, Stage.STATEMENTS) or {}).get("statements", [])
    a_nodes = [
        n
        for n in (_output(first, Stage.CONCEPTS) or {}).get("proposal", {}).get("nodes", [])
        if n.get("evidence")
    ]
    b_nodes = [
        n
        for n in (_output(second, Stage.CONCEPTS) or {}).get("proposal", {}).get("nodes", [])
        if n.get("evidence")
    ]
    s_both, s_a, s_b = _split(a_statements, b_statements, _same_statement)
    c_both, c_a, c_b = _split(a_nodes, b_nodes, _same_concept)

    def statement(item: dict[str, Any]) -> dict[str, Any]:
        return {"kind": item.get("kind"), "text": item.get("text"), "quote": item.get("quote")}

    def concept(item: dict[str, Any]) -> dict[str, Any]:
        return {
            "type": item.get("type"),
            "name": item.get("name"),
            "description": item.get("description"),
            "is_new": bool(item.get("is_new")),
        }

    return {
        "statements": {
            "both": s_both,
            "only_first": [statement(s) for s in s_a],
            "only_second": [statement(s) for s in s_b],
        },
        "concepts": {
            "both": c_both,
            "only_first": [concept(c) for c in c_a],
            "only_second": [concept(c) for c in c_b],
        },
    }


# --- Use a trial's result as the source's own --------------------------------------


def promote(session: Session, settings: Settings, source: Source, trial: Trial) -> None:
    """Make a trial's result the source's result, without extracting again.

    The source's statements, concepts and everything after them are retracted, as
    "Extract again" would; the trial's two runs are copied in as the source's runs; and
    the source goes on to review, or to commit when review is off. The trial keeps its
    own runs, so it can still be compared.
    """
    if trial.status != "succeeded":
        raise TrialRefused("trial_not_finished", "Only a finished trial can be used.")
    if not is_settled(source):
        raise TrialRefused("source_busy", "This source is still being processed.")
    runs = runs_of(session, [trial.id])[trial.id]
    by_stage = {
        stage: next(
            (r for r in reversed(runs) if r.kind == stage.value and r.status == "succeeded"),
            None,
        )
        for stage in TRIAL_STAGES
    }
    statements_run, concepts_run = by_stage[Stage.STATEMENTS], by_stage[Stage.CONCEPTS]
    if statements_run is None or concepts_run is None or concepts_run.raw_output is None:
        raise TrialRefused("trial_not_finished", "Only a finished trial can be used.")
    assert statements_run.raw_output is not None

    # The trial matched against the atlas as it was then. If a concept it joined has
    # been deleted since, its matching no longer holds.
    proposal: dict[str, Any] = concepts_run.raw_output["proposal"]
    reused = {uuid.UUID(n["node_id"]) for n in proposal["nodes"] if not n["is_new"]}
    present = set(session.scalars(select(Node.id).where(Node.id.in_(reused)))) if reused else set()
    if present != reused:
        raise TrialRefused(
            "atlas_changed",
            "Your atlas has changed since this trial ran, so its matching is out of date. "
            "Run the trial again.",
        )

    # A conversation is committed in batches of segments. The trial read every segment
    # there was, and its copies must say so: with no range, nothing would count as
    # committed and the next batch would start again from the first turn.
    batch: tuple[int, int] | None = None
    if source.kind == SourceKind.CHAT.value:
        calls = statements_run.raw_output.get("calls", [])
        read = max((int(call["window"][1]) for call in calls), default=0)
        last = session.scalar(select(func.max(Segment.idx)).where(Segment.source_id == source.id))
        if last is None or read != int(last) + 1:
            raise TrialRefused(
                "source_changed",
                "This conversation has gone on since the trial ran. Run the trial again.",
            )
        batch = (0, int(last))

    queue.cancel_pending(session, source.id)
    later = STAGE_ORDER[STAGE_ORDER.index(Stage.STATEMENTS) :]
    for run_id in session.scalars(
        select(Run.id)
        .where(
            Run.source_id == source.id,
            Run.kind.in_([s.value for s in later]),
            Run.status != "retracted",
        )
        .order_by(Run.started_at.desc(), Run.id.desc())
    ).all():
        atlas_store.retract_run(session, run_id)

    copies: dict[Stage, Run] = {}
    for stage, run in ((Stage.STATEMENTS, statements_run), (Stage.CONCEPTS, concepts_run)):
        copy = Run(
            user_id=source.user_id,
            source_id=source.id,
            kind=stage.value,
            pipeline_version=run.pipeline_version,
            prompt_version=run.prompt_version,
            schema_version=run.schema_version,
            model=run.model,
            effort=run.effort,
            status="succeeded",
            raw_output=run.raw_output,
            # The calls were paid for by the trial; the copy says where it came from.
            usage={**(run.usage or {}), "from_trial": str(trial.id)},
            finished_at=func.now(),
            segment_from=batch[0] if batch else None,
            segment_to=batch[1] if batch else None,
        )
        session.add(copy)
        session.flush()
        copies[stage] = copy

    # From here on the source runs with the trial's models, should a stage run again.
    model_choice.set_for_source(
        source, model_choice.chosen(settings, dict(trial.models)).as_choice()
    )
    trial.status = "promoted"
    drafts = kept_drafts(
        session, copies[Stage.STATEMENTS].id, statements_run.raw_output["statements"]
    )
    if reviewing(session, source) and to_decide(session, source, drafts, proposal):
        carry_forward(session, source, copies[Stage.CONCEPTS], drafts, proposal)
        source.status = SourceStatus.NEEDS_REVIEW.value
    else:
        payload = queue.batch_payload(*batch) if batch else None
        queue.enqueue(session, source.user_id, source.id, Stage.COMMIT, payload=payload)
        source.status = STATUS_DURING[Stage.COMMIT].value
    session.flush()
