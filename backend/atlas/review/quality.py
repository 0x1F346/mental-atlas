"""Quality counts: what the owner approved, edited, rejected and later changed (plan v2 6A).

Counts only: no names, quotes or text leave this module. A decision carried forward
from before a reprocess, and an edit re-applied after one, repeat an earlier choice
and are not counted again. A change the pipeline proposed is counted once, as a verdict.
"""

import datetime
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.models import ItemEdit, ReviewDecision, Run, Source
from atlas.review.edits import PROPOSED, REAPPLIED
from atlas.review.items import Verdict

UNKNOWN_TYPE = "unknown"


@dataclass
class Tally:
    """Review verdicts, and changes made after commit."""

    approved: int = 0
    edited: int = 0
    rejected: int = 0
    changed_after: int = 0  # Edits, merges and splits after commit.
    deleted_after: int = 0
    restored_after: int = 0

    def add_verdict(self, verdict: str) -> None:
        setattr(self, verdict, getattr(self, verdict) + 1)

    def add_action(self, action: str) -> None:
        if action == "delete":
            self.deleted_after += 1
        elif action == "restore":
            self.restored_after += 1
        else:
            self.changed_after += 1


@dataclass
class Outcome:
    """What became of the concepts found in one source."""

    found: int = 0
    # Joined a concept that was in the atlas already.
    joined: int = 0
    # Became a concept of its own, split off by the owner ones included.
    new: int = 0
    rejected: int = 0

    def add(self, verdict: str, is_new: bool) -> None:
        self.found += 1
        if verdict == Verdict.REJECTED:
            self.rejected += 1
        elif is_new:
            self.new += 1
        else:
            self.joined += 1


@dataclass
class Quality:
    total: Tally = field(default_factory=Tally)
    by_item_kind: dict[str, Tally] = field(default_factory=lambda: defaultdict(Tally))
    by_concept_type: dict[str, Tally] = field(default_factory=lambda: defaultdict(Tally))
    # What a proposed change would have done: rename, merge, mark and the others.
    by_change: dict[str, Tally] = field(default_factory=lambda: defaultdict(Tally))
    by_source: dict[uuid.UUID, Tally] = field(default_factory=lambda: defaultdict(Tally))
    outcomes: dict[uuid.UUID, Outcome] = field(default_factory=lambda: defaultdict(Outcome))
    # Keyed by the Monday of the week.
    by_week: dict[datetime.date, Tally] = field(default_factory=lambda: defaultdict(Tally))
    # Reasons given for rejections, edits and deletes.
    reasons: Counter[str] = field(default_factory=Counter)
    sources: dict[uuid.UUID, Source] = field(default_factory=dict)


def _week(at: datetime.datetime) -> datetime.date:
    day = at.astimezone(datetime.UTC).date()
    return day - datetime.timedelta(days=day.weekday())


@dataclass(frozen=True)
class Proposed:
    type: str = UNKNOWN_TYPE
    is_new: bool = True


def proposed_nodes(
    session: Session, run_ids: set[uuid.UUID]
) -> dict[tuple[uuid.UUID, str], Proposed]:
    """(run, proposed node id) -> what the model proposed."""
    found: dict[tuple[uuid.UUID, str], Proposed] = {}
    for run in session.scalars(select(Run).where(Run.id.in_(run_ids))):
        proposal = (run.raw_output or {}).get("proposal") or {}
        for node in proposal.get("nodes", []):
            found[(run.id, str(node["node_id"]))] = Proposed(
                str(node["type"]), bool(node["is_new"])
            )
    return found


def quality(session: Session) -> Quality:
    report = Quality()
    everything = session.scalars(select(ReviewDecision)).all()
    proposed = proposed_nodes(session, {d.run_id for d in everything})
    # What became of a source's runes is about its reading as it stands: every decision on
    # it, the ones kept from an earlier reading included, and none on what was replaced.
    replaced = set(session.scalars(select(Run.id).where(Run.status == "retracted")))
    for decision in everything:
        if decision.item_kind == "node" and decision.run_id not in replaced:
            node = proposed.get((decision.run_id, decision.item_key), Proposed())
            report.outcomes[decision.source_id].add(
                decision.verdict, node.is_new or decision.as_new
            )
    for decision in everything:
        if decision.carried_from is not None:
            continue
        tallies = [
            report.total,
            report.by_item_kind[decision.item_kind],
            report.by_source[decision.source_id],
            report.by_week[_week(decision.decided_at)],
        ]
        if decision.item_kind == "node":
            node = proposed.get((decision.run_id, decision.item_key), Proposed())
            tallies.append(report.by_concept_type[node.type])
        elif decision.item_kind == "change":
            tallies.append(report.by_change[decision.item_key.partition("|")[0]])
        for tally in tallies:
            tally.add_verdict(decision.verdict)
        if decision.reason and decision.verdict != "approved":
            report.reasons[decision.reason] += 1

    for entry in session.scalars(select(ItemEdit)):
        if {REAPPLIED, PROPOSED} & set(entry.after or {}):
            continue
        tallies = [
            report.total,
            report.by_item_kind[entry.target_kind],
            report.by_week[_week(entry.edited_at)],
        ]
        if entry.source_id is not None:
            tallies.append(report.by_source[entry.source_id])
        if entry.target_kind == "node" and entry.before:
            tallies.append(report.by_concept_type[str(entry.before.get("type", UNKNOWN_TYPE))])
        for tally in tallies:
            tally.add_action(entry.action)
        if entry.reason:
            report.reasons[entry.reason] += 1

    report.sources = {
        s.id: s for s in session.scalars(select(Source).where(Source.id.in_(report.by_source)))
    }
    return report
