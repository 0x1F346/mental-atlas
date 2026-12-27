"""An invented atlas with a row in every exported table. For the export tests."""

import datetime
import json
import uuid
from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from atlas.db.models import (
    CalendarFeed,
    CalendarItem,
    CheckIn,
    CompanionNote,
    CompanionState,
    Constellation,
    ConstellationEdit,
    Conversation,
    ConversationTurn,
    Experiment,
    Export,
    FollowUpQuestion,
    Highlight,
    HomeworkItem,
    IntakeEvent,
    ItemEdit,
    JournalEntry,
    Journey,
    JourneyEntry,
    LabResult,
    LibraryItem,
    MediaFile,
    Node,
    OverlayLabel,
    Practice,
    PracticeSession,
    Recommendation,
    Regimen,
    ReviewDecision,
    ReviewNote,
    Run,
    SafetyEvent,
    SafetyPlan,
    Schedule,
    Segment,
    SignalImport,
    SignalPoint,
    SignalSeries,
    Statement,
    StatementReview,
    Substance,
    TherapyAppointment,
    TherapyFlag,
    TopicPreference,
    Transcript,
    Trial,
)
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import VOCABULARY_VERSION
from atlas.evaluation.fixtures import ingest, load_fixture
from atlas.providers.base import Providers
from atlas.providers.fakes import FakeBlobStore
from tests.conftest import run_pipeline
from tests.test_extraction import use_oracle

NOW = datetime.datetime(2026, 3, 1, 9, 30, tzinfo=datetime.UTC)
# Words that appear nowhere else, so a test can look for them in a file.
DELETED_NAME = "a concept the owner deleted zq1"
REJECTED_NAME = "a concept the owner rejected zq2"
BEFORE_NAME = "a name before the owner changed it zq3"
DERIVED_NAME = "an invented blind spot zq4"
MERGED_NAME = "a concept merged away zq5"
RECORDING = b"an invented recording, standing in for audio"
PAGE = b"an invented page, standing in for a photograph"


@dataclass(frozen=True)
class Filled:
    source_id: uuid.UUID
    media_key: str
    raw_key: str
    page_key: str
    # Named by a row, held by nothing: an upload that never finished.
    missing_key: str
    deleted_node_id: uuid.UUID
    trial_run_id: uuid.UUID


def blobs_of(providers: Providers) -> FakeBlobStore:
    assert isinstance(providers.blobs, FakeBlobStore)
    return providers.blobs


def fill_every_table(user_id: uuid.UUID, providers: Providers) -> Filled:
    """One invented session through the pipeline, then a row for every table the
    pipeline did not reach, a deleted concept, a trial, a derived item and three files."""
    use_oracle(providers)
    with user_session(user_id) as session:
        source_id = ingest(session, user_id, load_fixture("session_one"))
    run_pipeline(providers)
    with user_session(user_id) as session:
        return _add_the_rest(session, user_id, source_id, blobs_of(providers))


def _add_the_rest(
    session: Session, user_id: uuid.UUID, source_id: uuid.UUID, blobs: FakeBlobStore
) -> Filled:
    run = session.scalars(select(Run).where(Run.source_id == source_id).order_by(Run.id)).first()
    statement = session.scalars(select(Statement).order_by(Statement.id)).first()
    assert run is not None and statement is not None
    segment = session.get(Segment, statement.segment_id)
    concepts = session.scalars(
        select(Node).where(Node.is_system.is_(False), Node.type == "feeling").order_by(Node.id)
    ).all()
    assert segment is not None and concepts

    media_key = f"media/{user_id}/{source_id}/original"
    raw_key = f"raw/{user_id}/{source_id}/transcript-v1.json"
    missing_key = f"media/{user_id}/{source_id}/audio.m4a"
    blobs.put(media_key, RECORDING, "audio/mpeg")
    blobs.put(raw_key, json.dumps({"words": []}).encode(), "application/json")
    for key, role in ((media_key, "original"), (missing_key, "audio")):
        session.add(
            MediaFile(
                user_id=user_id,
                source_id=source_id,
                storage_key=key,
                mime_type="audio/mpeg",
                bytes=len(RECORDING),
                sha256=uuid.uuid4().hex,
                role=role,
            )
        )
    session.add(
        Transcript(
            user_id=user_id,
            source_id=source_id,
            provider="fake",
            model="fake-transcriber",
            raw_response_key=raw_key,
            pipeline_version=1,
            run_id=run.id,
        )
    )

    trial = Trial(user_id=user_id, source_id=source_id, label="invented", status="succeeded")
    session.add(trial)
    session.flush()
    trial_run = Run(
        user_id=user_id,
        source_id=source_id,
        kind="statements",
        pipeline_version=1,
        status="succeeded",
        trial_id=trial.id,
        raw_output={"statements": []},
    )
    session.add(trial_run)

    conversation = Conversation(user_id=user_id, started_at=NOW)
    session.add(conversation)
    session.flush()
    said = ConversationTurn(
        user_id=user_id,
        conversation_id=conversation.id,
        idx=0,
        role="owner",
        text="An invented thing the owner said.",
        segment_id=segment.id,
    )
    answered = ConversationTurn(
        user_id=user_id,
        conversation_id=conversation.id,
        idx=1,
        role="ljos",
        text="An invented reply.",
        cited=[{"kind": "node", "id": str(concepts[0].id)}],
    )
    session.add_all([said, answered])
    session.flush()
    session.add_all(
        [
            CompanionState(user_id=user_id, last_conversation_id=conversation.id, last_seen_at=NOW),
            CompanionNote(
                user_id=user_id,
                conversation_id=conversation.id,
                turn_id=said.id,
                quote_start=0,
                quote_end=10,
                text="An invented note.",
                state="linked",
                statement_id=statement.id,
                played_back_turn_id=answered.id,
            ),
            StatementReview(
                user_id=user_id, statement_id=statement.id, verdict="confirmed", origin="noted"
            ),
            SafetyPlan(user_id=user_id, sections={"what_helps": ["an invented walk"]}),
            SafetyEvent(user_id=user_id, class_="low", conversation_id=conversation.id, at=NOW),
            CheckIn(
                user_id=user_id,
                at=NOW,
                mood=3,
                energy=4,
                sleep_hours=7.5,
                sleep_quality=4,
                tags=["invented", "rested"],
            ),
            TopicPreference(
                user_id=user_id, scope="life_area", target="family", preference="not_now"
            ),
            Export(user_id=user_id, kind="full", status="failed", error="unexpected_error"),
            TherapyAppointment(
                user_id=user_id, at=NOW, source_id=source_id, notes_for_session="An invented note."
            ),
            HomeworkItem(
                user_id=user_id,
                text="An invented thing to try.",
                from_source_id=source_id,
                from_statement_id=statement.id,
                due_on=NOW.date(),
                state="proposed",
                origin="intention",
            ),
            TherapyFlag(
                user_id=user_id,
                target_kind="statement",
                target_id=statement.id,
                note="An invented why.",
            ),
        ]
    )

    substance = Substance(user_id=user_id, name="Inventol", kind="supplement", form="tablet")
    session.add(substance)
    session.flush()
    regimen = Regimen(
        user_id=user_id,
        substance_id=substance.id,
        dose_text="one invented tablet",
        schedule={"kind": "daily", "times": ["08:00"]},
        started_on=NOW.date(),
        reason_text="An invented reason.",
    )
    session.add(regimen)
    session.flush()
    session.add_all(
        [
            IntakeEvent(
                user_id=user_id, regimen_id=regimen.id, due_at=NOW, at=NOW, outcome="taken"
            ),
            LabResult(user_id=user_id, at=NOW, name="Invented level", value="4.2", unit="u/l"),
        ]
    )

    series = SignalSeries(
        user_id=user_id, key="steps", name="Steps", unit="count", origin="import", importer="csv"
    )
    brought = SignalImport(
        user_id=user_id, importer="csv", status="done", points_read=1, points_added=1
    )
    session.add_all([series, brought])
    session.flush()
    session.add(
        SignalPoint(
            user_id=user_id, series_id=series.id, at=NOW, value=4200.0, import_id=brought.id
        )
    )

    practice = Practice(
        user_id=user_id, kind="other", title="Invented", origin="link", url="https://app.invalid/"
    )
    session.add(practice)
    session.flush()
    session.add(PracticeSession(user_id=user_id, practice_id=practice.id, started_at=NOW))

    journey = Journey(user_id=user_id, title="Invented", checklist=[])
    session.add(journey)
    session.flush()
    session.add(
        JourneyEntry(
            user_id=user_id, journey_id=journey.id, phase="preparation", source_id=source_id
        )
    )

    session.add(
        Experiment(
            user_id=user_id,
            title="Invented",
            linked_node_ids=[],
            starts_on=NOW.date(),
            ends_on=NOW.date(),
            outcome_source_id=source_id,
        )
    )

    book = LibraryItem(user_id=user_id, kind="book", title="Invented")
    session.add(book)
    session.flush()
    session.add(
        Highlight(
            user_id=user_id, library_item_id=book.id, text="Invented.", note_source_id=source_id
        )
    )
    session.add(
        Recommendation(
            user_id=user_id,
            kind="book",
            title="Invented",
            creator="Invented",
            reason="Invented.",
            cited_node_ids=[str(uuid.uuid4())],
            run_id=run.id,
            library_item_id=book.id,
        )
    )

    session.add(
        FollowUpQuestion(
            user_id=user_id,
            source_id=source_id,
            run_id=run.id,
            text="An invented question?",
            node_ids=[concepts[0].id],
            state="dismissed",
            closed_at=NOW,
            dismiss_reason="An invented reason.",
        )
    )
    session.add(
        OverlayLabel(user_id=user_id, framework="cbt", node_type="feeling", term="Invented")
    )
    named = Constellation(
        user_id=user_id,
        anchor_kind="hub",
        anchor_id=uuid.uuid4(),
        life_area="work",
        name="Invented",
        note="An invented note.",
        member_ids=[uuid.uuid4()],
    )
    session.add(named)
    session.flush()
    session.add(
        ConstellationEdit(
            user_id=user_id,
            constellation_id=named.id,
            before={"name": None, "note": None},
            after={"name": "Invented", "note": "An invented note."},
        )
    )
    session.add(
        Schedule(user_id=user_id, job_kind="weekly_review", cron="0 6 * * 1", next_run_at=NOW)
    )

    feed = CalendarFeed(
        user_id=user_id, url="https://calendar.invalid/invented.ics", name="Invented", status="ok"
    )
    session.add(feed)
    session.flush()
    session.add(
        CalendarItem(
            user_id=user_id, feed_id=feed.id, uid="invented-1", starts_at=NOW, title="Invented"
        )
    )

    entry_id = uuid.uuid4()
    page_key = f"journal/{user_id}/{entry_id}/page"
    blobs.put(page_key, PAGE, "image/png")
    session.add(
        JournalEntry(
            id=entry_id,
            user_id=user_id,
            way="page",
            body="An invented page, corrected.",
            page_key=page_key,
            page_mime="image/png",
            read_status="read",
            read_text="An invented page, as read.",
        )
    )

    rejected = ReviewDecision(
        user_id=user_id,
        source_id=source_id,
        run_id=run.id,
        item_kind="node",
        item_key="invented-1",
        fingerprint="feeling:invented",
        verdict="rejected",
        reason="other",
        edited_payload={"name": REJECTED_NAME},
    )
    session.add(rejected)
    session.flush()
    session.add_all(
        [
            ReviewDecision(
                user_id=user_id,
                source_id=source_id,
                run_id=run.id,
                item_kind="node",
                item_key="invented-2",
                fingerprint="feeling:invented",
                verdict="rejected",
                carried_from=rejected.id,
            ),
            ReviewNote(
                user_id=user_id,
                source_id=source_id,
                item_kind="node",
                fingerprint="feeling:invented",
                about="feeling",
                text="An invented note.",
            ),
            ItemEdit(
                user_id=user_id,
                target_kind="node",
                target_id=concepts[0].id,
                fingerprint="feeling:invented",
                action="edit",
                before={"name": BEFORE_NAME},
                after={"name": concepts[0].name},
            ),
        ]
    )

    def concept(name: str, kind: str, **more: object) -> Node:
        return Node(
            user_id=user_id,
            type=kind,
            name=name,
            normalized_name=name,
            status="hypothesis",
            noticed_by=["ai"],
            schema_version=VOCABULARY_VERSION,
            **more,
        )

    deleted = concept(DELETED_NAME, "feeling", run_id=run.id)
    session.add_all(
        [
            deleted,
            concept(DERIVED_NAME, "blind_spot", run_id=run.id),
            concept(MERGED_NAME, "feeling", state="merged", merged_into_id=concepts[0].id),
        ]
    )
    session.flush()
    session.execute(
        update(Node).where(Node.id == deleted.id).values(deleted_at=NOW, deleted_reason="other")
    )
    session.flush()
    return Filled(
        source_id=source_id,
        media_key=media_key,
        raw_key=raw_key,
        page_key=page_key,
        missing_key=missing_key,
        deleted_node_id=deleted.id,
        trial_run_id=trial_run.id,
    )
