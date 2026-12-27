"""Where the pipeline meets review: the pause after a proposal, and the rulings commit applies."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.models import ItemEdit, Node, ReviewDecision, Run, Segment, Source
from atlas.domain.generated.vocabulary import SourceStatus
from atlas.pipeline import queue
from atlas.pipeline.runner import StageContext
from atlas.pipeline.stages import STATUS_DURING, Next, Outcome, Stage, Wait
from atlas.review.edits import PROPOSED
from atlas.review.items import ItemKind, ProposedItem, Ruling, Verdict, proposed_items
from atlas.review.modes import ReviewMode, review_mode


def reviewing(session: Session, source: Source) -> bool:
    return review_mode(session, source.kind) is ReviewMode.ALWAYS


def pause_for_review(ctx: StageContext, outcome: Next, drafts: list[dict[str, Any]]) -> Outcome:
    """With review on for this kind, keep the proposal on the run and wait for the owner.

    Decisions made on an earlier run of this source are carried onto this one first.
    """
    if not reviewing(ctx.session, ctx.source):
        return outcome
    assert outcome.raw_output is not None
    proposal = outcome.raw_output["proposal"]
    # With nothing to decide it does not wait in Review (D-141). A concept of the atlas
    # that is only named again is not something to decide (D-176).
    if not to_decide(ctx.session, ctx.source, drafts, proposal):
        return outcome
    carry_forward(ctx.session, ctx.source, ctx.run, drafts, proposal)
    return Wait(
        SourceStatus.NEEDS_REVIEW,
        usage=outcome.usage,
        raw_output=outcome.raw_output,
        model=outcome.model,
        prompt_version=outcome.prompt_version,
        effort=outcome.effort,
    )


def to_decide(
    session: Session, source: Source, drafts: list[dict[str, Any]], proposal: dict[str, Any]
) -> bool:
    """Whether a proposal holds anything for the owner to decide on."""
    return bool(proposed_items(source.id, drafts, proposal, segment_starts(session, source.id)))


def segment_starts(session: Session, source_id: uuid.UUID) -> dict[str, int]:
    return {
        str(segment_id): start
        for segment_id, start in session.execute(
            select(Segment.id, Segment.start_char).where(Segment.source_id == source_id)
        )
    }


def rulings(session: Session, run: Run) -> dict[tuple[ItemKind, str], Ruling]:
    return {
        (ItemKind(d.item_kind), d.item_key): Ruling(Verdict(d.verdict), d.edited_payload, d.as_new)
        for d in session.scalars(select(ReviewDecision).where(ReviewDecision.run_id == run.id))
    }


def existing_node(session: Session, node_id: str) -> dict[str, Any]:
    """What a match split off as new keeps from the concept it was matched to."""
    node = session.get(Node, uuid.UUID(node_id))
    if node is None:
        return {}
    return {
        "type": node.type,
        "kind": node.kind,
        "description": node.description or "",
        "attributes": dict(node.attributes),
    }


def resume_after_review(session: Session, source: Source) -> None:
    """The owner pressed commit: queue the commit stage, which applies their decisions."""
    # A chat source commits the batch that was reviewed: its newest proposal's range.
    proposal = session.scalars(
        select(Run)
        .where(
            Run.source_id == source.id,
            Run.kind == Stage.CONCEPTS.value,
            Run.status == "succeeded",
            Run.segment_from.is_not(None),
        )
        .order_by(Run.started_at.desc(), Run.id.desc())
    ).first()
    payload = queue.batch_payload(proposal.segment_from, proposal.segment_to) if proposal else None
    queue.enqueue(session, source.user_id, source.id, Stage.COMMIT, payload=payload)
    source.status = STATUS_DURING[Stage.COMMIT].value


def carry_forward(
    session: Session,
    source: Source,
    run: Run,
    drafts: list[dict[str, Any]],
    proposal: dict[str, Any],
) -> int:
    """Copy this source's earlier decisions onto a new proposal, matched by fingerprint.

    After a reprocess the source's rows are new, so decisions are found again by what
    they were about, not by id. The newest earlier decision for each fingerprint wins.
    An item that already has a decision on this run keeps it. A change to the atlas that
    was approved and made is asked about anew: when it is proposed again the owner has
    since undone it, and an old yes must not undo that. Earlier decisions that
    match nothing stay where they are; the review window lists them as unmatched.
    Returns how many were carried.
    """
    items = proposed_items(source.id, drafts, proposal, segment_starts(session, source.id))
    decided = {
        (d.item_kind, d.item_key)
        for d in session.scalars(select(ReviewDecision).where(ReviewDecision.run_id == run.id))
    }
    earlier: dict[str, ReviewDecision] = {}
    for d in session.scalars(
        select(ReviewDecision)
        .where(ReviewDecision.source_id == source.id, ReviewDecision.run_id != run.id)
        .order_by(ReviewDecision.decided_at, ReviewDecision.id)
    ):
        earlier[d.fingerprint] = d
    carried = 0
    for item in items:
        previous = earlier.get(item.fingerprint)
        if previous is None or previous.item_kind != item.kind.value:
            continue
        if (item.kind.value, item.key) in decided:
            continue
        if item.kind is ItemKind.CHANGE and _was_made(session, previous):
            continue
        session.add(
            ReviewDecision(
                user_id=source.user_id,
                source_id=source.id,
                run_id=run.id,
                item_kind=item.kind.value,
                item_key=item.key,
                fingerprint=item.fingerprint,
                verdict=previous.verdict,
                reason=previous.reason,
                edited_payload=_carried_payload(previous, item),
                as_new=previous.as_new,
                carried_from=previous.id,
            )
        )
        carried += 1
    session.flush()
    return carried


def _was_made(session: Session, decision: ReviewDecision) -> bool:
    """Whether the change this decision was about has been made to the atlas."""
    target = uuid.UUID(decision.item_key.partition("|")[2])
    edits = select(ItemEdit.id).where(
        ItemEdit.target_id == target, ItemEdit.after[PROPOSED].astext == str(decision.run_id)
    )
    return session.scalar(select(edits.exists())) or False


def _carried_payload(previous: ReviewDecision, item: ProposedItem) -> dict[str, Any] | None:
    """An edited relationship names its ends by proposal ids, which a reprocess changes.

    Ends are left as proposed; only the fields that do not name another item carry.
    """
    payload = previous.edited_payload
    if payload is None or item.kind is not ItemKind.EDGE:
        return payload
    return {
        k: v
        for k, v in payload.items()
        if k not in ("from_node_id", "to_node_id", "context_event_id")
    }


def unmatched_decisions(session: Session, source: Source, run: Run) -> list[ReviewDecision]:
    """Earlier decisions on this source that no item of `run` matches, newest per fingerprint."""
    current = set(
        session.scalars(select(ReviewDecision.fingerprint).where(ReviewDecision.run_id == run.id))
    )
    carried = set(
        session.scalars(
            select(ReviewDecision.carried_from).where(
                ReviewDecision.run_id == run.id, ReviewDecision.carried_from.is_not(None)
            )
        )
    )
    latest: dict[str, ReviewDecision] = {}
    for d in session.scalars(
        select(ReviewDecision)
        .where(ReviewDecision.source_id == source.id, ReviewDecision.run_id != run.id)
        .order_by(ReviewDecision.decided_at, ReviewDecision.id)
    ):
        latest[d.fingerprint] = d
    return [d for fp, d in latest.items() if fp not in current and d.id not in carried]
