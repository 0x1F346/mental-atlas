"""What the owner says about the pipeline's work, and the report of it (D-179).

Two things a verdict cannot hold: a note on one finding, and something that should have
been found. Both are the owner's own words about the pipeline. They are never evidence,
no model reads them, and they are never logged.

The report is for the owner to read, and to share if they choose, so that the pipeline
can be made better. It carries counts, verdicts, reasons and those notes. It names no
source and holds no name, quote or text of the atlas.
"""

import datetime
import uuid
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.ids import new_id
from atlas.db.models import ReviewDecision, ReviewNote, Run, Source
from atlas.domain.generated.vocabulary import NodeType
from atlas.review.items import ItemKind, Verdict
from atlas.review.quality import Outcome, Tally, proposed_nodes, quality

MAX_NOTE_CHARS = 1000
# What can have been missed besides a kind of concept.
MISSED_OTHERS = ("connection", "change", "other")
MISSED_ABOUT = (*(t.value for t in NodeType if t is not NodeType.UNSORTED), *MISSED_OTHERS)


def notes_on(session: Session, source_id: uuid.UUID) -> dict[tuple[str, str], ReviewNote]:
    """The notes on a source's items, by (kind, fingerprint)."""
    found = session.scalars(
        select(ReviewNote).where(
            ReviewNote.source_id == source_id, ReviewNote.item_kind.is_not(None)
        )
    )
    return {(str(note.item_kind), str(note.fingerprint)): note for note in found}


def write_note(
    session: Session, source: Source, kind: ItemKind, fingerprint: str, about: str, text: str
) -> None:
    """Keep the note on one item. No words left takes it away."""
    note = notes_on(session, source.id).get((kind.value, fingerprint))
    words = text.strip()
    if not words:
        if note is not None:
            session.delete(note)
    elif note is None:
        session.add(
            ReviewNote(
                id=new_id(),
                user_id=source.user_id,
                source_id=source.id,
                item_kind=kind.value,
                fingerprint=fingerprint,
                about=about,
                text=words,
            )
        )
    else:
        note.text = words
        note.updated_at = datetime.datetime.now(datetime.UTC)
    session.flush()


def missed(session: Session, source_id: uuid.UUID) -> list[ReviewNote]:
    """What the owner says was not found in a source, in the order they said it."""
    return list(
        session.scalars(
            select(ReviewNote)
            .where(ReviewNote.source_id == source_id, ReviewNote.item_kind.is_(None))
            .order_by(ReviewNote.created_at, ReviewNote.id)
        )
    )


# --- The report -------------------------------------------------------------------


@dataclass
class Finding:
    """One finding the owner changed, refused or wrote about."""

    kind: str
    about: str
    verdict: str | None = None
    reason: str | None = None
    joined: bool | None = None
    as_new: bool = False
    changed: list[str] = field(default_factory=list)
    note: str | None = None

    def line(self) -> str:
        said = [
            f"{_words(self.about)} ({KINDS[self.kind]})" if self.kind != "statement" else "words"
        ]
        if self.as_new:
            said.append("was joined to a rune that was there, and should have been new")
        elif self.joined is not None:
            said.append("joined to a rune that was there" if self.joined else "new")
        said.append(self.verdict or "not decided, or no longer found")
        if self.changed:
            said.append(f"changed: {', '.join(_words(name) for name in self.changed)}")
        if self.reason:
            said.append(f"why: {_words(self.reason)}")
        line = f"- {'; '.join(said)}"
        return f"{line}\n{_quoted(self.note)}" if self.note else line


KINDS = {"node": "rune", "edge": "connection", "change": "suggested change", "statement": "words"}


def _words(value: str) -> str:
    return value.replace("_", " ").lower()


def _quoted(text: str) -> str:
    return "\n".join(f"  > {line}" for line in text.splitlines())


def _about(decision: ReviewDecision, node_type: str) -> str:
    if decision.item_kind == ItemKind.NODE.value:
        return node_type
    if decision.item_kind == ItemKind.STATEMENT.value:
        return "statement"
    return decision.item_key.partition("|")[0]


def _findings(session: Session) -> dict[uuid.UUID, list[Finding]]:
    """What was not simply approved, and what has a note, by source."""
    replaced = set(session.scalars(select(Run.id).where(Run.status == "retracted")))
    decisions = [
        decision
        for decision in session.scalars(
            select(ReviewDecision).order_by(ReviewDecision.item_kind, ReviewDecision.id)
        )
        if decision.run_id not in replaced
    ]
    proposed = proposed_nodes(session, {decision.run_id for decision in decisions})
    notes = {
        (note.source_id, note.item_kind, note.fingerprint): note
        for note in session.scalars(
            select(ReviewNote)
            .where(ReviewNote.item_kind.is_not(None))
            .order_by(ReviewNote.created_at, ReviewNote.id)
        )
    }
    found: dict[uuid.UUID, list[Finding]] = defaultdict(list)
    for decision in decisions:
        note = notes.pop((decision.source_id, decision.item_kind, decision.fingerprint), None)
        if decision.verdict == Verdict.APPROVED.value and not decision.as_new and note is None:
            continue
        node = proposed.get((decision.run_id, decision.item_key))
        found[decision.source_id].append(
            Finding(
                kind=decision.item_kind,
                about=_about(decision, node.type if node else "unknown"),
                verdict=decision.verdict,
                reason=decision.reason,
                joined=not node.is_new if node else None,
                as_new=decision.as_new,
                changed=sorted(decision.edited_payload or {}),
                note=note.text if note else None,
            )
        )
    for (source_id, kind, _), note in notes.items():
        found[source_id].append(Finding(kind=str(kind), about=note.about, note=note.text))
    return found


def _made_with(session: Session, source_id: uuid.UUID) -> str:
    """Which wording and which model each stage last ran with."""
    last: dict[str, str] = {}
    for run in session.scalars(
        select(Run)
        .where(Run.source_id == source_id, Run.prompt_version.is_not(None))
        .where(Run.status != "retracted")
        .order_by(Run.started_at, Run.id)
    ):
        last[run.kind] = f"{_words(run.kind)}: {run.prompt_version}, {run.model or 'no model'}"
    return "; ".join(last[kind] for kind in sorted(last)) or "not known"


def _counted(tally: Tally, outcome: Outcome) -> list[str]:
    lines = [
        f"- Decided: {tally.approved} approved, {tally.edited} edited, {tally.rejected} rejected",
        f"- Runes found: {outcome.found}, of which {outcome.joined} joined one that was there, "
        f"{outcome.new} new, {outcome.rejected} rejected",
    ]
    if tally.changed_after or tally.deleted_after:
        lines.append(
            f"- After the commit: {tally.changed_after} changed, {tally.deleted_after} deleted"
        )
    return lines


def report(session: Session) -> str:
    """The whole report, as Markdown. Sources are numbered, never named."""
    counts = quality(session)
    findings = _findings(session)
    gaps: dict[uuid.UUID, list[ReviewNote]] = defaultdict(list)
    for note in session.scalars(
        select(ReviewNote)
        .where(ReviewNote.item_kind.is_(None))
        .order_by(ReviewNote.created_at, ReviewNote.id)
    ):
        gaps[note.source_id].append(note)
    wanted = set(counts.by_source) | set(findings) | set(gaps)
    sources = session.scalars(
        select(Source).where(Source.id.in_(wanted)).order_by(Source.occurred_at, Source.id)
    ).all()
    out = [
        "# What the pipeline got right and wrong",
        "",
        "Counts, verdicts and the owner's notes. No names of sources, no quotes and no text of "
        "the atlas. The lines marked with > are the owner's own words.",
    ]
    if not sources:
        return "\n".join([*out, "", "Nothing has been reviewed yet.", ""])
    for number, source in enumerate(sources, start=1):
        out += ["", f"## {number}. {_words(source.kind).capitalize()}", ""]
        tally = counts.by_source.get(source.id, Tally())
        out += _counted(tally, counts.outcomes.get(source.id, Outcome()))
        out.append(f"- Made with: {_made_with(session, source.id)}")
        if gaps[source.id]:
            out += ["", "### Missed", ""]
            for note in gaps[source.id]:
                out.append(f"- {_words(note.about)}\n{_quoted(note.text)}")
        if findings[source.id]:
            out += ["", "### Changed, refused or noted", ""]
            out += [finding.line() for finding in findings[source.id]]
    if counts.reasons:
        out += ["", "## Reasons given, over everything", ""]
        out += [f"- {_words(reason)}: {count}" for reason, count in counts.reasons.most_common()]
    return "\n".join([*out, ""])
