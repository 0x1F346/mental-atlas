"""Bulk extraction through the provider's batch interface (M16-T2).

A source marked for bulk extraction runs its statements and concepts stages with the
same code and the same prompts as any other. Only the way its model calls are answered
differs. The stage is given a model that answers from what earlier batches returned;
at the first call it has no answer for, the stage stops, the missing calls go out as
one batch, and the job waits. When the batch has ended the stage runs again from the
top, now with those answers, and gets one step further. A stage is a function of its
inputs, so running it again asks the same questions in the same order.

Answers are kept on the run between attempts and are replaced by the stage's own
output when it finishes. Calls that are small and many (the match decisions) are not
batched: they are answered directly, once, after the last batch.
"""

import dataclasses
import hashlib
import json
from collections.abc import Callable, Sequence
from typing import Any

from atlas.db.models import Source, Trial
from atlas.domain.generated.vocabulary import SourceKind
from atlas.pipeline.runner import StageContext
from atlas.pipeline.stages import Defer, Outcome, Stage, StageError
from atlas.providers.base import ExtractionModel, ToolCall, ToolResult

# Where a source keeps the choice, in `sources.metadata`.
METADATA_KEY = "bulk"
# Where a job keeps the batch it waits for, in `jobs.payload`.
PAYLOAD_KEY = "batch"
# Where a run keeps the answers so far, in `runs.raw_output`, until the stage finishes.
ANSWERS_KEY = "batch_answers"

BULK_STAGES = (Stage.STATEMENTS, Stage.CONCEPTS)
BATCHED_PURPOSES = frozenset(
    {"statements", "statements_repair", "concepts", "concepts_repair", "concepts_group"}
)


class Pending(Exception):
    """Calls with no answer yet. Carries the requests by key; never logged."""

    def __init__(self, requests: dict[str, ToolCall]) -> None:
        super().__init__(f"{len(requests)} calls wait for a batch")
        self.requests = requests


def request_key(request: ToolCall) -> str:
    """The same for the same question, whichever attempt asks it. Fits a batch's limit
    on ids (64 characters, letters, digits, hyphen and underscore) and ends in the
    purpose, which is all a batch result says about its request."""
    body = json.dumps(
        {
            "model": request.model,
            "system": [[block.text, block.cache] for block in request.system],
            "user": [block.text for block in request.user],
            "tool": request.tool,
            "max_tokens": request.max_tokens,
            "effort": request.effort,
        },
        sort_keys=True,
    )
    return f"{hashlib.sha256(body.encode()).hexdigest()[:40]}-{request.purpose}"


class Replay:
    """An `ExtractionModel` that answers batched calls from earlier batches' results."""

    def __init__(self, direct: ExtractionModel, answers: dict[str, ToolResult]) -> None:
        self._direct, self._answers = direct, answers

    def call(self, request: ToolCall) -> ToolResult:
        if request.purpose not in BATCHED_PURPOSES:
            return self._direct.call(request)
        key = request_key(request)
        answer = self._answers.get(key)
        if answer is None:
            raise Pending({key: request})
        return answer


def call_all(model: ExtractionModel, requests: Sequence[ToolCall]) -> list[ToolResult]:
    """Answers to calls that do not depend on each other, in order. In a bulk run the
    ones still unanswered go out together in one batch, not one batch each."""
    results: list[ToolResult] = []
    missing: dict[str, ToolCall] = {}
    for request in requests:
        try:
            results.append(model.call(request))
        except Pending as pending:
            missing.update(pending.requests)
    if missing:
        raise Pending(missing)
    return results


def wanted(source: Source) -> bool:
    return bool(source.metadata_.get(METADATA_KEY))


def mark(source: Source, bulk: bool) -> None:
    metadata = {k: v for k, v in source.metadata_.items() if k != METADATA_KEY}
    if bulk:
        metadata[METADATA_KEY] = True
    source.metadata_ = metadata


def applies(source: Source, stage: Stage, trial: Trial | None) -> bool:
    """A trial is a comparison the owner waits for, and a conversation is extracted
    while it goes on: neither is bulk work."""
    return (
        stage in BULK_STAGES
        and trial is None
        and source.kind != SourceKind.CHAT.value
        and wanted(source)
    )


def _stored(raw_output: dict[str, Any] | None) -> dict[str, ToolResult]:
    kept = (raw_output or {}).get(ANSWERS_KEY) or {}
    return {
        key: ToolResult(data=item["data"], model=item["model"], usage=item["usage"])
        for key, item in kept.items()
    }


def run(ctx: StageContext, handler: Callable[[StageContext], Outcome]) -> Outcome:
    """One attempt of a bulk stage: take in a finished batch, run the stage on what is
    known, and send what it still lacks."""
    poll = ctx.settings.batch_poll_seconds
    state: dict[str, Any] = dict(ctx.job.payload.get(PAYLOAD_KEY) or {})
    answers = _stored(ctx.run.raw_output)
    if state.get("id"):
        fetched = ctx.providers.batches.fetch(state["id"])
        if fetched is None:
            return Defer(poll)
        for key, answer in fetched.items():
            if answer.result is not None:
                answers[key] = answer.result
            elif not answer.retryable:
                raise StageError(answer.error or "batch_failed")
            # A request that ran out of time is simply asked again in the next batch.
        ctx.run.raw_output = {
            ANSWERS_KEY: {key: dataclasses.asdict(result) for key, result in answers.items()}
        }
        state = {"round": state.get("round", 0)}
        ctx.remember(**{PAYLOAD_KEY: state})

    replaying = dataclasses.replace(
        ctx,
        providers=dataclasses.replace(
            ctx.providers, extraction=Replay(ctx.providers.extraction, answers)
        ),
    )
    # Whatever the stage wrote before it stopped for an answer is undone.
    savepoint = ctx.session.begin_nested()
    try:
        outcome = handler(replaying)
    except Pending as pending:
        savepoint.rollback()
        rounds = int(state.get("round", 0)) + 1
        if rounds > ctx.settings.batch_max_rounds:
            raise StageError("batch_rounds_exceeded") from None
        batch_id = ctx.providers.batches.submit(pending.requests)
        ctx.remember(**{PAYLOAD_KEY: {"id": batch_id, "round": rounds}})
        return Defer(poll)
    savepoint.commit()
    return outcome
