"""Where the pipeline meets review: the pause after a proposal, and the rulings commit applies."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.models import Node, ReviewDecision, Run, Segment, Source
from atlas.domain.generated.vocabulary import SourceStatus
from atlas.pipeline import queue
from atlas.pipeline.runner import StageContext
from atlas.pipeline.stages import STATUS_DURING, Next, Outcome, Stage, Wait
from atlas.review.items import ItemKind, Ruling, Verdict
from atlas.review.modes import ReviewMode, review_mode


def reviewing(session: Session, source: Source) -> bool:
    return review_mode(session, source.kind) is ReviewMode.ALWAYS


def pause_for_review(ctx: StageContext, outcome: Next) -> Outcome:
    """With review on for this kind, keep the proposal on the run and wait for the owner."""
    if not reviewing(ctx.session, ctx.source):
        return outcome
    return Wait(
        SourceStatus.NEEDS_REVIEW,
        usage=outcome.usage,
        raw_output=outcome.raw_output,
        model=outcome.model,
        prompt_version=outcome.prompt_version,
    )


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
    queue.enqueue(session, source.user_id, source.id, Stage.COMMIT)
    source.status = STATUS_DURING[Stage.COMMIT].value
