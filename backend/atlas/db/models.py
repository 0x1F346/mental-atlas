"""Table models for the four layers.

Every table has id (time-ordered UUID), user_id and created_at, and a row-level
security policy created in the same migration as the table. Value sets come from
the generated vocabulary and are enforced by generated check constraints.
"""

import datetime
import uuid
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from atlas.db.ids import new_id

type Json = dict[str, Any]


class Base(DeclarativeBase):
    type_annotation_map = {  # noqa: RUF012
        uuid.UUID: PgUUID(as_uuid=True),
        datetime.datetime: DateTime(timezone=True),
        datetime.date: Date,
        str: Text,
        dict[str, Any]: JSONB,
    }


class Row(Base):
    """Columns shared by every table."""

    __abstract__ = True

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


def _fk(target: str, ondelete: str = "CASCADE") -> ForeignKey:
    return ForeignKey(target, ondelete=ondelete)


class SoftDeletable:
    """A row the owner can delete and restore. Reads skip deleted rows (atlas.db.live)."""

    deleted_at: Mapped[datetime.datetime | None]
    deleted_reason: Mapped[str | None]


# --- Accounts ---------------------------------------------------------------


class User(Row):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]


class Session(Row):
    """Server-side sign-in session. Only a hash of its token is stored."""

    __tablename__ = "sessions"

    token_hash: Mapped[str] = mapped_column(unique=True)
    csrf_token: Mapped[str]
    expires_at: Mapped[datetime.datetime]
    # What the phone is called, for a sign-in from the app (D-181). None in a browser.
    device: Mapped[str | None]


# --- Run log ----------------------------------------------------------------


class Run(Row):
    """One execution of one pipeline stage. Every atlas write carries its id."""

    __tablename__ = "runs"

    source_id: Mapped[uuid.UUID | None] = mapped_column(_fk("sources.id"))
    kind: Mapped[str]
    pipeline_version: Mapped[int]
    prompt_version: Mapped[str | None]
    schema_version: Mapped[int | None]
    model: Mapped[str | None]
    # Reasoning effort asked for, on the stages that set one.
    effort: Mapped[str | None]
    status: Mapped[str] = mapped_column(default="running")
    raw_output: Mapped[Json | None]
    usage: Mapped[Json | None]
    error: Mapped[str | None]
    started_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime.datetime | None]
    # Set on a run a trial made. Such a run is left out of every read that does not ask
    # for trial runs (atlas.db.live), and writes nothing to the atlas.
    trial_id: Mapped[uuid.UUID | None] = mapped_column(_fk("trials.id"))
    # A batch of a chat source: the segment indexes it covers, both included. Empty on
    # a run of a whole source.
    segment_from: Mapped[int | None]
    segment_to: Mapped[int | None]


class Trial(Row):
    """One source run again with a chosen set of models, to compare (D-083).

    A trial writes no statement, concept, relationship, evidence or review item: only its
    own runs and the call rows that record what they cost.
    """

    __tablename__ = "trials"

    source_id: Mapped[uuid.UUID] = mapped_column(_fk("sources.id"))
    label: Mapped[str | None]
    # The model and effort for every use, as chosen when the trial was made.
    models: Mapped[Json] = mapped_column(default=dict, server_default="{}")
    status: Mapped[str] = mapped_column(default="queued", server_default="queued")
    error: Mapped[str | None]
    started_at: Mapped[datetime.datetime | None]
    finished_at: Mapped[datetime.datetime | None]


class ProviderCall(Row):
    """What one call to an outside provider used. Counts only, never content.

    Written in its own transaction, so the calls of a failed attempt are kept.
    """

    __tablename__ = "provider_calls"

    source_id: Mapped[uuid.UUID | None] = mapped_column(_fk("sources.id"))
    run_id: Mapped[uuid.UUID | None] = mapped_column(_fk("runs.id", ondelete="SET NULL"))
    provider: Mapped[str]
    model: Mapped[str]
    purpose: Mapped[str]
    input_tokens: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    output_tokens: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    cache_read_tokens: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    cache_write_tokens: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    audio_ms: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    key_terms: Mapped[bool] = mapped_column(default=False, server_default="false")
    batch: Mapped[bool] = mapped_column(default=False, server_default="false")


class Job(Row):
    """One queued pipeline stage for one source. Claimed through atlas_claim_job()."""

    __tablename__ = "jobs"

    # None only for an item job (an owner's edit), which belongs to no source.
    source_id: Mapped[uuid.UUID | None] = mapped_column(_fk("sources.id"))
    stage: Mapped[str]
    status: Mapped[str] = mapped_column(default="queued", server_default="queued")
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    run_after: Mapped[datetime.datetime] = mapped_column(server_default=func.now())
    locked_at: Mapped[datetime.datetime | None]
    locked_by: Mapped[str | None]
    payload: Mapped[Json] = mapped_column(default=dict, server_default="{}")
    error: Mapped[str | None]


# --- Layer 1: sources -------------------------------------------------------


class Source(Row):
    __tablename__ = "sources"

    kind: Mapped[str]
    title: Mapped[str]
    occurred_at: Mapped[datetime.datetime]
    status: Mapped[str] = mapped_column(default="uploaded")
    language: Mapped[str | None]
    metadata_: Mapped[Json] = mapped_column("metadata", default=dict, server_default="{}")


class MediaFile(Row):
    __tablename__ = "media_files"

    source_id: Mapped[uuid.UUID] = mapped_column(_fk("sources.id"))
    storage_key: Mapped[str]
    mime_type: Mapped[str]
    bytes: Mapped[int | None] = mapped_column(BigInteger)
    duration_ms: Mapped[int | None]
    sha256: Mapped[str | None]
    role: Mapped[str]


class Transcript(Row):
    __tablename__ = "transcripts"

    source_id: Mapped[uuid.UUID] = mapped_column(_fk("sources.id"))
    provider: Mapped[str]
    model: Mapped[str]
    raw_response_key: Mapped[str | None]
    pipeline_version: Mapped[int]
    run_id: Mapped[uuid.UUID | None] = mapped_column(_fk("runs.id"))


class Speaker(Row):
    __tablename__ = "speakers"

    source_id: Mapped[uuid.UUID] = mapped_column(_fk("sources.id"))
    provider_label: Mapped[str]
    role: Mapped[str | None]
    person_node_id: Mapped[uuid.UUID | None] = mapped_column(_fk("nodes.id", "SET NULL"))
    method: Mapped[str | None]
    confidence: Mapped[float | None] = mapped_column(Float)


class Segment(Row):
    __tablename__ = "segments"

    source_id: Mapped[uuid.UUID] = mapped_column(_fk("sources.id"))
    speaker_id: Mapped[uuid.UUID] = mapped_column(_fk("speakers.id"))
    idx: Mapped[int]
    start_ms: Mapped[int | None]
    end_ms: Mapped[int | None]
    start_char: Mapped[int]
    end_char: Mapped[int]
    text: Mapped[str]
    # [[char offset in text, start_ms, end_ms], ...] per word, to find the moment of a quote.
    words: Mapped[list[Any] | None] = mapped_column(JSONB)


# --- Conversation -----------------------------------------------------------


class Conversation(Row):
    """One sitting with Ljós. `state` is his state; `summary` is derived."""

    __tablename__ = "conversations"

    source_id: Mapped[uuid.UUID | None] = mapped_column(_fk("sources.id", "SET NULL"))
    started_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())
    ended_at: Mapped[datetime.datetime | None]
    state: Mapped[str] = mapped_column(default="listening", server_default="listening")
    # mirror, coach or challenger: which stance file is sent after the persona.
    stance: Mapped[str] = mapped_column(default="mirror", server_default="mirror")
    opened_from: Mapped[str | None]
    summary: Mapped[str | None]
    summary_run_id: Mapped[uuid.UUID | None] = mapped_column(_fk("runs.id", "SET NULL"))
    # What the summary left open, as short lines. Derived with the summary.
    open_threads: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    # Set when the owner deleted the conversation's source. Such a conversation is over,
    # is never batched again, and nothing of it is read back to anyone but the owner.
    retracted_at: Mapped[datetime.datetime | None]


class ConversationTurn(Row):
    """One thing said. An owner turn points at its segment once it has one; a turn of
    Ljós never gets one, so his words can never become evidence (rule 13)."""

    __tablename__ = "conversation_turns"

    conversation_id: Mapped[uuid.UUID] = mapped_column(_fk("conversations.id"))
    idx: Mapped[int]
    role: Mapped[str]
    text: Mapped[str]
    input_mode: Mapped[str | None]
    segment_id: Mapped[uuid.UUID | None] = mapped_column(_fk("segments.id", "SET NULL"))
    cited: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    safety_class: Mapped[str | None]
    model: Mapped[str | None]
    prompt_version: Mapped[str | None]
    # Set on the one turn in which Ljós offers the bad-day plan after going quiet.
    offers_plan: Mapped[bool] = mapped_column(default=False, server_default="false")
    # On a turn of Ljós that asks something: `follow` for a question about what the
    # owner just said, `new_topic` for one he raises himself.
    question: Mapped[str | None]


class CompanionState(Row):
    """What Ljós keeps about the relationship itself. One row per user."""

    __tablename__ = "companion_state"

    onboarding_stage: Mapped[str] = mapped_column(default="new", server_default="new")
    last_seen_at: Mapped[datetime.datetime | None]
    last_conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        _fk("conversations.id", "SET NULL")
    )
    sensitive_tiers_opened: Mapped[bool] = mapped_column(default=False, server_default="false")
    # When the owner last opened the map. Compared with, never shown (rule 17).
    map_seen_at: Mapped[datetime.datetime | None]


class ProfileBrief(Row):
    """A short standing page on what the atlas holds. Derived; rebuilt by the worker
    after a commit or an owner's edit. One row per user."""

    __tablename__ = "profile_briefs"

    body: Mapped[str]
    token_count: Mapped[int]
    built_from_commit: Mapped[uuid.UUID | None] = mapped_column(_fk("runs.id", "SET NULL"))
    run_id: Mapped[uuid.UUID | None] = mapped_column(_fk("runs.id", "SET NULL"))
    built_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class QuestionCandidate(Row):
    """Something Ljós may ask about: a part of the owner's life the atlas knows little
    about (plan v2 section 8.5). Derived; written again by the worker after a commit or
    an owner's change. The companion only marks one as asked."""

    __tablename__ = "question_candidates"

    life_area: Mapped[str]
    # The area and the group of concept types the question is about, as "work.around".
    topic_key: Mapped[str]
    # 1 light, 2 feelings, 3 sensitive.
    tier: Mapped[int] = mapped_column(SmallInteger)
    # Why it is here, as a code: nothing is known there, or only a little.
    reason: Mapped[str]
    state: Mapped[str] = mapped_column(default="open", server_default="open")
    # Its place in the queue, thinnest first.
    rank: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    asked_at: Mapped[datetime.datetime | None]
    # The turn of Ljós that asked it.
    asked_turn_id: Mapped[uuid.UUID | None] = mapped_column(
        _fk("conversation_turns.id", "SET NULL")
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(_fk("runs.id", "SET NULL"))


class FollowUpQuestion(Row):
    """A question about one input, written by the worker once the input is in the atlas,
    for the owner to answer or put away (D-148). An answer is a source of its own."""

    __tablename__ = "follow_up_questions"

    source_id: Mapped[uuid.UUID] = mapped_column(_fk("sources.id"))
    run_id: Mapped[uuid.UUID | None] = mapped_column(_fk("runs.id", "SET NULL"))
    # Written by a model. Content: never logged, and never evidence.
    text: Mapped[str]
    # The concepts it is about. Read through the live filter: it is shown only while
    # all of them are there.
    node_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(PgUUID(as_uuid=True)))
    # open, answered or dismissed.
    state: Mapped[str] = mapped_column(default="open", server_default="open")
    closed_at: Mapped[datetime.datetime | None]
    # The owner's words on why they put it away, if they gave any.
    dismiss_reason: Mapped[str | None]
    answer_source_id: Mapped[uuid.UUID | None] = mapped_column(_fk("sources.id", "SET NULL"))


class TopicPreference(Row):
    """What the owner has said about being asked: "not now" or "never" for a life area,
    one concept or one topic of the curiosity queue, or that a subject is welcome.
    Code keeps Ljós from raising what is off limits (plan v2 section 8.7)."""

    __tablename__ = "topic_preferences"

    # `life_area`, `node` or `topic_key`; `target` is the area's key, the concept's id
    # or the topic's key.
    scope: Mapped[str]
    target: Mapped[str]
    preference: Mapped[str]
    # When a "not now" ends by itself. Empty: it holds until the owner lifts it.
    until: Mapped[datetime.datetime | None]
    # Where it was said: in settings, or to Ljós in a conversation.
    origin: Mapped[str] = mapped_column(default="settings", server_default="settings")
    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class CompanionNote(Row):
    """Something Ljós noticed in an owner turn: an exact span of it and his short note.
    Provisional until the pipeline's statement for the same words is committed."""

    __tablename__ = "companion_notes"

    conversation_id: Mapped[uuid.UUID] = mapped_column(_fk("conversations.id"))
    turn_id: Mapped[uuid.UUID] = mapped_column(_fk("conversation_turns.id"))
    quote_start: Mapped[int]
    quote_end: Mapped[int]
    text: Mapped[str]
    state: Mapped[str] = mapped_column(default="provisional", server_default="provisional")
    statement_id: Mapped[uuid.UUID | None] = mapped_column(_fk("statements.id", "SET NULL"))
    played_back_at: Mapped[datetime.datetime | None]
    # What kind of thing was noticed: a belief, a feeling, something sensitive, or other.
    kind: Mapped[str | None]
    # The turn of Ljós that read the note back to the owner, if one did.
    played_back_turn_id: Mapped[uuid.UUID | None] = mapped_column(
        _fk("conversation_turns.id", "SET NULL")
    )
    # What the owner answered when the note was read back, and the turn that answered.
    verdict: Mapped[str | None]
    verdict_turn_id: Mapped[uuid.UUID | None] = mapped_column(
        _fk("conversation_turns.id", "SET NULL")
    )


class StatementReview(Row):
    """The owner's verdict on one statement: from a playback in conversation, or from
    "What Ljós noted". `removed` goes with a soft delete of the statement."""

    __tablename__ = "statement_reviews"

    statement_id: Mapped[uuid.UUID] = mapped_column(_fk("statements.id"))
    verdict: Mapped[str]
    correction_turn_id: Mapped[uuid.UUID | None] = mapped_column(
        _fk("conversation_turns.id", "SET NULL")
    )
    origin: Mapped[str]


# --- Safety -----------------------------------------------------------------


class SafetyPlan(Row):
    """The owner's bad-day plan: plain data they wrote when well. One row per user."""

    __tablename__ = "safety_plan"

    sections: Mapped[Json] = mapped_column(default=dict, server_default="{}")
    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class SafetyEvent(Row):
    """That the safety check fired, and how. A class and a time, never what was said."""

    __tablename__ = "safety_events"

    at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())
    class_: Mapped[str] = mapped_column("class")
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(_fk("conversations.id", "SET NULL"))


# --- Signals ----------------------------------------------------------------


class CheckIn(Row):
    """How the owner said they were at one moment. A signal: entered by the owner, never
    inferred and never written by a model (rule 15). The note is not here; it is a
    source of kind `check_in`, and this row points at it."""

    __tablename__ = "check_ins"

    at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())
    # 1 (lowest) to 5 (highest).
    mood: Mapped[int] = mapped_column(SmallInteger)
    energy: Mapped[int] = mapped_column(SmallInteger)
    sleep_hours: Mapped[float | None] = mapped_column(Numeric(3, 1, asdecimal=False))
    sleep_quality: Mapped[int | None] = mapped_column(SmallInteger)
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")
    note_source_id: Mapped[uuid.UUID | None] = mapped_column(_fk("sources.id", "SET NULL"))


class JournalEntry(Row):
    """One journal entry (plan v2 section 9.3): a draft while it is being written, and
    afterwards the record of how it came in. Its text reaches the atlas only as a source,
    once the owner says it is done; `source_id` then points at that source."""

    __tablename__ = "journal_entries"

    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())
    occurred_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())
    # How it came in: written, guided, spoken, page or file.
    way: Mapped[str]
    title: Mapped[str | None]
    body: Mapped[str] = mapped_column(default="", server_default="")
    # The line Ljós offered for a guided entry. Shown beside the entry, never part of it.
    prompt: Mapped[str | None]
    prompt_version: Mapped[str | None]
    source_id: Mapped[uuid.UUID | None] = mapped_column(_fk("sources.id"))
    finished_at: Mapped[datetime.datetime | None]
    # A photographed page: where its image is kept, and how its reading stands
    # (waiting for the image, reading, read or failed). `read_text` is the reading as
    # it came; `body` is that text as the owner corrected it.
    page_key: Mapped[str | None]
    page_mime: Mapped[str | None]
    read_status: Mapped[str | None]
    read_error: Mapped[str | None]
    read_text: Mapped[str | None]
    read_model: Mapped[str | None]
    read_prompt_version: Mapped[str | None]


# --- Body signals (M22) --------------------------------------------------------


class SignalSeries(Row):
    """One measure the owner keeps over time: steps, sleep, weight, anything (plan v2
    section 9.6). `visible` is the owner's switch: a series is charted only when on."""

    __tablename__ = "signal_series"

    # A short name for addresses and files, unique for the owner: "steps".
    key: Mapped[str]
    name: Mapped[str]
    unit: Mapped[str] = mapped_column(default="", server_default="")
    # manual (entered by hand) or import (first brought in from a file).
    origin: Mapped[str]
    importer: Mapped[str | None]
    visible: Mapped[bool] = mapped_column(default=False, server_default="false")
    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class SignalImport(Row):
    """One file of the owner's brought in by an importer. The file itself is removed
    once it has been read; the record stays."""

    __tablename__ = "signal_imports"

    importer: Mapped[str]
    file_key: Mapped[str | None]
    # waiting (for the file), queued, done or failed.
    status: Mapped[str] = mapped_column(default="waiting", server_default="waiting")
    # A code, never content.
    error: Mapped[str | None]
    range_from: Mapped[datetime.datetime | None]
    range_to: Mapped[datetime.datetime | None]
    points_read: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    points_added: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    finished_at: Mapped[datetime.datetime | None]


class SignalPoint(Row):
    """One value of a series at one moment. Entered by the owner or read from their
    own file; never inferred, and never written by a model (rule 15). A series holds
    one value for one moment."""

    __tablename__ = "signal_points"

    series_id: Mapped[uuid.UUID] = mapped_column(_fk("signal_series.id"))
    at: Mapped[datetime.datetime]
    value: Mapped[float] = mapped_column(Float)
    import_id: Mapped[uuid.UUID | None] = mapped_column(_fk("signal_imports.id", "SET NULL"))


# --- Medication and supplements (M21) ------------------------------------------


class Substance(Row):
    """Something the owner takes: a medication, a supplement, a hormone or other
    (plan v2 section 9.6). The owner's own record; no model writes one (rule 15)."""

    __tablename__ = "substances"

    # Content: never logged.
    name: Mapped[str]
    kind: Mapped[str] = mapped_column(default="medication", server_default="medication")
    form: Mapped[str] = mapped_column(default="", server_default="")
    notes: Mapped[str] = mapped_column(default="", server_default="")
    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class Regimen(Row):
    """How the owner takes a substance, from one date to another. `dose_text` is
    stored exactly as typed: code never parses, converts or compares a dose. Ending a
    regimen keeps it; a change of dose is a new regimen."""

    __tablename__ = "regimens"

    substance_id: Mapped[uuid.UUID] = mapped_column(_fk("substances.id"))
    # Content: never logged.
    dose_text: Mapped[str]
    # {"kind": "daily" | "weekly" | "as_needed", "times": ["08:00"], "weekdays": [0..6]}
    schedule: Mapped[Json]
    started_on: Mapped[datetime.date]
    ended_on: Mapped[datetime.date | None]
    reason_text: Mapped[str] = mapped_column(default="", server_default="")
    prescriber: Mapped[str] = mapped_column(default="", server_default="")
    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class IntakeEvent(Row):
    """What the owner logged for one dose: taken, skipped or late. Written only by
    the owner's own tap. `due_at` is the scheduled time it answers, absent for a dose
    taken as needed."""

    __tablename__ = "intake_events"

    regimen_id: Mapped[uuid.UUID] = mapped_column(_fk("regimens.id"))
    due_at: Mapped[datetime.datetime | None]
    at: Mapped[datetime.datetime]
    outcome: Mapped[str]
    # Content: never logged.
    note: Mapped[str] = mapped_column(default="", server_default="")


class LabResult(Row):
    """A lab result the owner chose to keep, as they typed it, with a file if they
    attached one. Nothing reads a value: no range is checked and nothing is flagged."""

    __tablename__ = "lab_results"

    at: Mapped[datetime.datetime]
    # Content: never logged.
    name: Mapped[str]
    value: Mapped[str] = mapped_column(default="", server_default="")
    unit: Mapped[str] = mapped_column(default="", server_default="")
    range_text: Mapped[str] = mapped_column(default="", server_default="")
    file_key: Mapped[str | None]
    file_mime: Mapped[str | None]


# --- Practices (M24) -----------------------------------------------------------


class Practice(Row):
    """Something the owner can do: a built-in script, a link to an app of their own,
    or a script generated from their atlas (plan v2 section 9.7). A generated one is
    a draft until the owner has read it and said it may be used."""

    __tablename__ = "practices"

    # meditation, breathwork, guided or other.
    kind: Mapped[str]
    # Content for a link or a generated practice: never logged.
    title: Mapped[str]
    # built_in, generated or link.
    origin: Mapped[str]
    # Which built-in script this row stands for.
    built_in_key: Mapped[str | None]
    # Content for a generated practice: never logged.
    script: Mapped[str] = mapped_column(default="", server_default="")
    # For audio, which arrives with M31.
    audio_key: Mapped[str | None]
    url: Mapped[str | None]
    minutes: Mapped[int | None]
    # The run that wrote a generated script.
    run_id: Mapped[uuid.UUID | None] = mapped_column(_fk("runs.id", "SET NULL"))
    # draft (generated, not yet read by the owner) or ready.
    status: Mapped[str] = mapped_column(default="ready", server_default="ready")
    reviewed_at: Mapped[datetime.datetime | None]
    # For a generated practice: the ids of the atlas items it was written around.
    cited: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    # A Behaviour of kind coping_tool in the atlas that the owner linked this to.
    coping_tool_id: Mapped[uuid.UUID | None] = mapped_column(_fk("nodes.id", "SET NULL"))
    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class PracticeSession(Row):
    """One time the owner did a practice. Started and ended by the owner's own taps;
    never inferred and never written by a model (rule 15). The note is not here: it is
    a source of kind `note`, and this row points at it."""

    __tablename__ = "practice_sessions"

    practice_id: Mapped[uuid.UUID] = mapped_column(_fk("practices.id"))
    started_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())
    ended_at: Mapped[datetime.datetime | None]
    before_check_in_id: Mapped[uuid.UUID | None] = mapped_column(_fk("check_ins.id", "SET NULL"))
    after_check_in_id: Mapped[uuid.UUID | None] = mapped_column(_fk("check_ins.id", "SET NULL"))
    note_source_id: Mapped[uuid.UUID | None] = mapped_column(_fk("sources.id", "SET NULL"))


# --- Journeys (M25) --------------------------------------------------------------


class Journey(Row):
    """A planned psychedelic or other intensive session of the owner's own (plan v2
    section 9.8): what they prepared, who sits with them, and the days after. Every
    word in it is the owner's. Content: never logged."""

    __tablename__ = "journeys"

    title: Mapped[str]
    planned_for: Mapped[datetime.datetime | None]
    # preparing, ready, in_session, integrating or closed.
    stage: Mapped[str] = mapped_column(default="preparing", server_default="preparing")
    intention: Mapped[str] = mapped_column(default="", server_default="")
    setting: Mapped[str] = mapped_column(default="", server_default="")
    sitter_name: Mapped[str] = mapped_column(default="", server_default="")
    sitter_contact: Mapped[str] = mapped_column(default="", server_default="")
    # When the owner said they go ahead with no sitter recorded.
    sitter_override_at: Mapped[datetime.datetime | None]
    # [{"id": ..., "text": ..., "done": bool}]; one standing item is always there.
    checklist: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
    grounding_notes: Mapped[str] = mapped_column(default="", server_default="")
    playlist_url: Mapped[str | None]
    started_at: Mapped[datetime.datetime | None]
    ended_at: Mapped[datetime.datetime | None]
    # The owner's word that Ljós may ask about the days after.
    follow_up: Mapped[bool] = mapped_column(default=False, server_default="false")
    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class JourneyEntry(Row):
    """Something the owner wrote or recorded around a journey. It is a source of its
    own, and this row points at it."""

    __tablename__ = "journey_entries"

    journey_id: Mapped[uuid.UUID] = mapped_column(_fk("journeys.id"))
    # preparation, session (a voice note, held until afterwards) or integration.
    phase: Mapped[str]
    source_id: Mapped[uuid.UUID] = mapped_column(_fk("sources.id"))
    # The owner's mark: bring this to therapy.
    for_therapy: Mapped[bool] = mapped_column(default=False, server_default="false")


# --- Experiments (M26) -----------------------------------------------------------


class Experiment(Row):
    """Something the owner is trying for a while, to see what it does (plan v2 section
    9.9). Every word in it is the owner's. Content: never logged."""

    __tablename__ = "experiments"

    title: Mapped[str]
    # What the owner wants to find out.
    question: Mapped[str] = mapped_column(default="", server_default="")
    # The ids of the atlas items it concerns.
    linked_node_ids: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    # What is watched: a series key, or a check-in measure written `check_in.mood`.
    series_key: Mapped[str | None]
    starts_on: Mapped[datetime.date]
    ends_on: Mapped[datetime.date]
    # running or closed.
    state: Mapped[str] = mapped_column(default="running", server_default="running")
    # How the owner said it went: a source of kind `note`.
    outcome_source_id: Mapped[uuid.UUID | None] = mapped_column(_fk("sources.id", "SET NULL"))
    closed_at: Mapped[datetime.datetime | None]
    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


# --- The library (M27) -------------------------------------------------------------


class LibraryItem(Row):
    """Something the owner reads, listens to or watches (plan v2 section 9.10), with
    where they are with it and their own reason."""

    __tablename__ = "library_items"

    # book, article, podcast, video or other.
    kind: Mapped[str]
    title: Mapped[str]
    creator: Mapped[str] = mapped_column(default="", server_default="")
    # want, reading, finished or set_aside.
    state: Mapped[str] = mapped_column(default="want", server_default="want")
    started_on: Mapped[datetime.date | None]
    finished_on: Mapped[datetime.date | None]
    # The owner's own reason. Content: never logged.
    why: Mapped[str] = mapped_column(default="", server_default="")
    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class Highlight(Row):
    """A passage the owner marked. `text` is the author's words: it is kept here and
    never enters the pipeline or any model's context (rule 13). The owner's note on it
    is a source of kind `note`, and this row points at it."""

    __tablename__ = "highlights"

    library_item_id: Mapped[uuid.UUID] = mapped_column(_fk("library_items.id"))
    # The author's words. Never evidence, never logged.
    text: Mapped[str]
    # A page, a chapter, a minute.
    location: Mapped[str] = mapped_column(default="", server_default="")
    note_source_id: Mapped[uuid.UUID | None] = mapped_column(_fk("sources.id", "SET NULL"))


class Recommendation(Row):
    """A title a job proposed from the atlas, with the items that prompted it (plan v2
    section 9.10). Derived: written under a run and goes with it. Only a title the
    title search found is stored. `reason` is a model's words: never evidence."""

    __tablename__ = "recommendations"

    kind: Mapped[str]
    title: Mapped[str]
    creator: Mapped[str]
    # Content: never logged.
    reason: Mapped[str]
    cited_node_ids: Mapped[list[str]] = mapped_column(JSONB)
    # new, saved or dismissed.
    state: Mapped[str] = mapped_column(default="new", server_default="new")
    run_id: Mapped[uuid.UUID] = mapped_column(_fk("runs.id"))
    # The library item a saved suggestion became.
    library_item_id: Mapped[uuid.UUID | None] = mapped_column(_fk("library_items.id", "SET NULL"))
    decided_at: Mapped[datetime.datetime | None]


# --- The owner's calendar, read-only (M23) -------------------------------------


class CalendarFeed(Row):
    """An address the owner gave of a calendar of theirs. The app reads it and never
    writes to it (D-040)."""

    __tablename__ = "calendar_feeds"

    # A secret of the owner's: a private calendar link carries its own key. Never logged.
    url: Mapped[str]
    # The owner's name for it. Content: never logged.
    name: Mapped[str] = mapped_column(default="", server_default="")
    # waiting (for its first read), ok or failed.
    status: Mapped[str] = mapped_column(default="waiting", server_default="waiting")
    # A code, never content.
    error: Mapped[str | None]
    last_fetched_at: Mapped[datetime.datetime | None]


class CalendarItem(Row):
    """One occasion last read from a feed. Replaced whole at every read."""

    __tablename__ = "calendar_items"

    feed_id: Mapped[uuid.UUID] = mapped_column(_fk("calendar_feeds.id"))
    uid: Mapped[str] = mapped_column(default="", server_default="")
    # For an all-day occasion: midnight UTC of its date.
    starts_at: Mapped[datetime.datetime]
    ends_at: Mapped[datetime.datetime | None]
    all_day: Mapped[bool] = mapped_column(default=False, server_default="false")
    # Content: never logged.
    title: Mapped[str] = mapped_column(default="", server_default="")


# --- Therapy hub (M20) --------------------------------------------------------


class TherapyAppointment(Row):
    """When the owner sees their therapist (plan v2 section 9.4). `source_id` is the
    recording of that session once it is uploaded; the notes are the owner's own."""

    __tablename__ = "therapy_appointments"

    at: Mapped[datetime.datetime]
    source_id: Mapped[uuid.UUID | None] = mapped_column(_fk("sources.id", "SET NULL"))
    # Content: never logged.
    notes_for_session: Mapped[str] = mapped_column(default="", server_default="")
    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())
    # The brief the worker built from the atlas, and when it last built one (also
    # when it found nothing to say).
    brief_insight_id: Mapped[uuid.UUID | None] = mapped_column(_fk("insights.id", "SET NULL"))
    brief_built_at: Mapped[datetime.datetime | None]
    # The owner's own version of the brief, once they have edited it. Content: never logged.
    brief_text: Mapped[str | None]
    brief_edited_at: Mapped[datetime.datetime | None]


class HomeworkItem(Row):
    """Something the owner means to do between sessions. The owner's own list: an
    item is written by them, or proposed to them and theirs once they accept it."""

    __tablename__ = "homework_items"

    # Content: never logged.
    text: Mapped[str]
    # Where a proposed item came from: the session, and the statement if it rests on one.
    from_source_id: Mapped[uuid.UUID | None] = mapped_column(_fk("sources.id", "SET NULL"))
    from_statement_id: Mapped[uuid.UUID | None] = mapped_column(_fk("statements.id", "SET NULL"))
    # For a therapist's suggestion: the transcript line it rests on, and where the
    # therapist's words are in that line.
    from_segment_id: Mapped[uuid.UUID | None] = mapped_column(_fk("segments.id", "SET NULL"))
    from_quote_start: Mapped[int | None]
    from_quote_end: Mapped[int | None]
    due_on: Mapped[datetime.date | None]
    # proposed (waiting for the owner), open, done or dropped.
    state: Mapped[str] = mapped_column(default="open", server_default="open")
    # The owner's words on how it went, once they are a source. Nothing sets it yet.
    outcome_source_id: Mapped[uuid.UUID | None] = mapped_column(_fk("sources.id", "SET NULL"))
    # Who it came from: the owner wrote it, or it was proposed from something the owner
    # said they meant to do, or from something the therapist suggested.
    origin: Mapped[str] = mapped_column(default="owner", server_default="owner")
    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())
    done_at: Mapped[datetime.datetime | None]


class TherapyFlag(Row):
    """The owner's mark on something to bring to therapy. It points at the thing and
    copies none of it; `part` is the line, when the thing is a line of a summary."""

    __tablename__ = "therapy_flags"

    target_kind: Mapped[str]
    target_id: Mapped[uuid.UUID]
    part: Mapped[int | None]
    # The owner's own words on why. Content: never logged.
    note: Mapped[str] = mapped_column(default="", server_default="")
    resolved_at: Mapped[datetime.datetime | None]


class Insight(Row):
    """Something written for the owner from the atlas: a session's summary, the brief
    before a session (plan v2 section 6B). Derived: it is written under a run and goes
    with it. `body` is paragraphs, each with the ids it cites; `cited` is all of them.
    The table refuses an insight that cites nothing."""

    __tablename__ = "insights"

    kind: Mapped[str]
    period_from: Mapped[datetime.datetime | None]
    period_to: Mapped[datetime.datetime | None]
    # Content: never logged.
    body: Mapped[Json]
    cited: Mapped[list[Any]] = mapped_column(JSONB)
    run_id: Mapped[uuid.UUID] = mapped_column(_fk("runs.id"))
    # The session a summary is about.
    source_id: Mapped[uuid.UUID | None] = mapped_column(_fk("sources.id"))


# --- Layer 2: statements ----------------------------------------------------


class Statement(SoftDeletable, Row):
    __tablename__ = "statements"

    source_id: Mapped[uuid.UUID] = mapped_column(_fk("sources.id"))
    segment_id: Mapped[uuid.UUID] = mapped_column(_fk("segments.id"))
    speaker_role: Mapped[str]
    quote: Mapped[str]
    quote_start_char: Mapped[int]
    quote_end_char: Mapped[int]
    start_ms: Mapped[int | None]
    end_ms: Mapped[int | None]
    text: Mapped[str]
    kind: Mapped[str]
    said_at: Mapped[datetime.datetime]
    about_time_text: Mapped[str | None]
    about_from: Mapped[datetime.date | None]
    about_to: Mapped[datetime.date | None]
    confidence: Mapped[float | None] = mapped_column(Float)
    run_id: Mapped[uuid.UUID] = mapped_column(_fk("runs.id"))
    embedding: Mapped[Any | None] = mapped_column(Vector())
    embedding_model: Mapped[str | None]
    embedding_dimension: Mapped[int | None]


# --- Layer 3: concepts ------------------------------------------------------


class Node(SoftDeletable, Row):
    __tablename__ = "nodes"

    type: Mapped[str]
    name: Mapped[str]
    normalized_name: Mapped[str]
    description: Mapped[str | None]
    kind: Mapped[str | None]
    attributes: Mapped[Json] = mapped_column(default=dict, server_default="{}")
    life_area_id: Mapped[uuid.UUID | None] = mapped_column(_fk("life_areas.id", "SET NULL"))
    life_area_weights: Mapped[Json] = mapped_column(default=dict, server_default="{}")
    # Computed from evidence by atlas.domain.rules; never set by hand.
    noticed_by: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")
    status: Mapped[str] = mapped_column(default="hypothesis")
    first_seen_at: Mapped[datetime.datetime | None]
    last_seen_at: Mapped[datetime.datetime | None]
    evidence_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    confidence: Mapped[float | None] = mapped_column(Float)
    state: Mapped[str] = mapped_column(default="active", server_default="active")
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(_fk("nodes.id", "SET NULL"))
    schema_version: Mapped[int]
    run_id: Mapped[uuid.UUID | None] = mapped_column(_fk("runs.id", "SET NULL"))
    # Created by the system (the owner's own Person node, the therapist); never retracted.
    is_system: Mapped[bool] = mapped_column(default=False, server_default="false")
    # Fields the owner set by hand ("name", "life_area"); a later commit never overwrites them.
    owner_set: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")
    # Other life areas the owner says this belongs to; the map shows an echo of it in each.
    also_in: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")
    # Chapters of their life the owner says this belongs to. Empty: its dates decide (D-121).
    chapters: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")
    embedding: Mapped[Any | None] = mapped_column(Vector())
    embedding_model: Mapped[str | None]
    embedding_dimension: Mapped[int | None]


class NodeAlias(Row):
    __tablename__ = "node_aliases"

    node_id: Mapped[uuid.UUID] = mapped_column(_fk("nodes.id"))
    alias: Mapped[str]
    normalized_alias: Mapped[str]
    run_id: Mapped[uuid.UUID | None] = mapped_column(_fk("runs.id", "SET NULL"))


class Edge(SoftDeletable, Row):
    __tablename__ = "edges"

    type: Mapped[str]
    from_node_id: Mapped[uuid.UUID] = mapped_column(_fk("nodes.id"))
    to_node_id: Mapped[uuid.UUID] = mapped_column(_fk("nodes.id"))
    context_event_id: Mapped[uuid.UUID | None] = mapped_column(_fk("nodes.id", "SET NULL"))
    attributes: Mapped[Json] = mapped_column(default=dict, server_default="{}")
    noticed_by: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")
    status: Mapped[str] = mapped_column(default="hypothesis")
    valid_from: Mapped[datetime.date | None]
    valid_to: Mapped[datetime.date | None]
    first_seen_at: Mapped[datetime.datetime | None]
    last_seen_at: Mapped[datetime.datetime | None]
    evidence_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    confidence: Mapped[float | None] = mapped_column(Float)
    state: Mapped[str] = mapped_column(default="active", server_default="active")
    run_id: Mapped[uuid.UUID | None] = mapped_column(_fk("runs.id", "SET NULL"))


class Evidence(SoftDeletable, Row):
    """Ties a statement to a node or an edge. Deleted with its statement."""

    __tablename__ = "evidence"

    statement_id: Mapped[uuid.UUID] = mapped_column(_fk("statements.id"))
    target_kind: Mapped[str]
    target_id: Mapped[uuid.UUID]
    stance: Mapped[str]
    basis: Mapped[str]
    confidence: Mapped[float | None] = mapped_column(Float)
    # Life-area weights this mention gave its concept; node weights are recomputed from these.
    life_area_weights: Mapped[Json | None]
    run_id: Mapped[uuid.UUID] = mapped_column(_fk("runs.id"))


class ResolutionDecision(Row):
    __tablename__ = "resolution_decisions"

    run_id: Mapped[uuid.UUID] = mapped_column(_fk("runs.id"))
    proposed: Mapped[Json]
    candidate_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(PgUUID(as_uuid=True)), default=list, server_default="{}"
    )
    decision: Mapped[str]
    matched_node_id: Mapped[uuid.UUID | None] = mapped_column(_fk("nodes.id", "SET NULL"))
    reason: Mapped[str | None]


# --- Review and edits (plan v2 section 6A) -----------------------------------


class ReviewDecision(Row):
    """The owner's verdict on one proposed item. Outlives its run, keyed by fingerprint."""

    __tablename__ = "review_decisions"

    source_id: Mapped[uuid.UUID] = mapped_column(_fk("sources.id"))
    run_id: Mapped[uuid.UUID] = mapped_column(_fk("runs.id"))
    item_kind: Mapped[str]
    item_key: Mapped[str]
    fingerprint: Mapped[str]
    verdict: Mapped[str]
    reason: Mapped[str | None]
    # Content: never logged.
    edited_payload: Mapped[Json | None]
    as_new: Mapped[bool] = mapped_column(default=False, server_default="false")
    carried_from: Mapped[uuid.UUID | None] = mapped_column(_fk("review_decisions.id", "SET NULL"))
    decided_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class ReviewNote(Row):
    """The owner's own words on one finding, or on something that was not found (D-179).
    About the pipeline and not about their life: never evidence, and read by no model."""

    __tablename__ = "review_notes"

    source_id: Mapped[uuid.UUID] = mapped_column(_fk("sources.id"))
    # The item it is on, found again after a reprocess. Both empty: something was missed.
    item_kind: Mapped[str | None]
    fingerprint: Mapped[str | None]
    # What kind of thing it is about: a type of concept, of relationship or of change.
    about: Mapped[str]
    # Content: never logged.
    text: Mapped[str]
    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class ItemEdit(Row):
    """One owner edit, delete, restore, merge or split. Append only."""

    __tablename__ = "item_edits"

    target_kind: Mapped[str]
    target_id: Mapped[uuid.UUID]
    source_id: Mapped[uuid.UUID | None] = mapped_column(_fk("sources.id"))
    fingerprint: Mapped[str]
    action: Mapped[str]
    # Content: never logged.
    before: Mapped[Json | None]
    after: Mapped[Json | None]
    reason: Mapped[str | None]
    edited_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class OverlayLabel(Row):
    """What one kind of concept is called in a therapy framework (M29-T2). It changes
    what is shown and nothing else: no item, job or model reads it."""

    __tablename__ = "overlay_labels"

    framework: Mapped[str]
    node_type: Mapped[str]
    term: Mapped[str]
    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class Constellation(Row):
    """The owner's own words on one constellation of the map: a name and a note (D-137).
    Which concepts are in a constellation is never stored as truth: it is worked out
    from the live atlas on every read. `member_ids` is only what the words were written
    about, so they can follow a constellation whose middle has moved."""

    __tablename__ = "constellations"

    # What held it together when the owner last wrote: a theme, or the concept in its
    # middle. Not a foreign key: a theme is written again by every run of its job, and
    # the owner's words must outlive that.
    anchor_kind: Mapped[str]
    anchor_id: Mapped[uuid.UUID]
    life_area: Mapped[str]
    # Content: never logged.
    name: Mapped[str | None]
    note: Mapped[str | None]
    member_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(PgUUID(as_uuid=True)), default=list, server_default="{}"
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class ConstellationEdit(Row):
    """One change the owner made to a constellation's name or note. Append only."""

    __tablename__ = "constellation_edits"

    constellation_id: Mapped[uuid.UUID] = mapped_column(_fk("constellations.id"))
    # Content: never logged.
    before: Mapped[Json]
    after: Mapped[Json]
    edited_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class UserSettings(Row):
    __tablename__ = "user_settings"

    # Source kind -> "always" or "off". A kind that is not listed is "always".
    review_modes: Mapped[Json] = mapped_column(default=dict, server_default="{}")
    # When the owner last opened their reviews. Never shown.
    reviews_seen_at: Mapped[datetime.datetime | None]
    # When the chapters of the owner's life were (D-121). No year: no date is placed.
    birth_year: Mapped[int | None]
    adolescence_from: Mapped[int] = mapped_column(default=13, server_default="13")
    adulthood_from: Mapped[int] = mapped_column(default=18, server_default="18")
    # The quiet music plays until the owner turns it off (D-125).
    music: Mapped[bool] = mapped_column(default=True, server_default="true")
    # The way of understanding people that Ljós leans on (D-152): companion/frameworks.py.
    companion_framework: Mapped[str] = mapped_column(default="none", server_default="none")
    # The short explanations over the atlas that the owner has put away (D-153).
    hints_seen: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")
    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class Schedule(Row):
    """One kind of job the worker runs for the owner at set times (plan v2 section 5).
    `cron` is a five-field line in UTC. A missed time runs once, never in a burst."""

    __tablename__ = "schedules"

    # weekly_review, monthly_review or backup.
    job_kind: Mapped[str]
    cron: Mapped[str]
    next_run_at: Mapped[datetime.datetime]
    last_run_at: Mapped[datetime.datetime | None]
    enabled: Mapped[bool] = mapped_column(default=True, server_default="true")
    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class Export(Row):
    """One export the owner asked for (plan v2 section 9.13). The rows are the log of
    what left the space: counts and codes, never content."""

    __tablename__ = "exports"

    # `full`: everything, to restore from. `curated`: one named profile, to share.
    kind: Mapped[str]
    profile: Mapped[str | None]
    # What the owner chose for a curated export, such as whether quotes go with it.
    options: Mapped[Json] = mapped_column(default=dict, server_default="{}")
    # Where the file is kept. Empty until it is written, and again once a later export
    # of the same kind has taken its place.
    file_key: Mapped[str | None]
    requested_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())
    status: Mapped[str] = mapped_column(default="queued", server_default="queued")
    error: Mapped[str | None]
    finished_at: Mapped[datetime.datetime | None]
    bytes: Mapped[int | None] = mapped_column(BigInteger)
    # Rows per table and files, as written.
    counts: Mapped[Json] = mapped_column(default=dict, server_default="{}")


# --- Derived by the analysis jobs (M17) ---------------------------------------
#
# Patterns, tensions and blind spots are rows of `nodes` and `edges` with derived types.


class Theme(Row):
    """A cluster of concepts inside one life area. Derived: written again by each run
    of the themes job; one that overlaps an earlier theme by half or more keeps that
    theme's id, name and colour. A grouping nobody stated, so always a hypothesis."""

    __tablename__ = "themes"

    life_area: Mapped[str]
    name: Mapped[str]
    # Who worded the name: the model, or code when the model gave none that could be kept.
    name_source: Mapped[str]
    # A place in the palette, kept for as long as the theme lives.
    colour: Mapped[int] = mapped_column(SmallInteger)
    status: Mapped[str] = mapped_column(default="hypothesis", server_default="hypothesis")
    run_id: Mapped[uuid.UUID] = mapped_column(_fk("runs.id"))
    updated_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())


class ThemeMember(Row):
    """One concept in a theme: what the theme cites."""

    __tablename__ = "theme_members"

    theme_id: Mapped[uuid.UUID] = mapped_column(_fk("themes.id"))
    node_id: Mapped[uuid.UUID] = mapped_column(_fk("nodes.id"))
    run_id: Mapped[uuid.UUID] = mapped_column(_fk("runs.id"))


# --- Layer 4: regions -------------------------------------------------------


class LifeArea(Row):
    __tablename__ = "life_areas"

    key: Mapped[str]
    name: Mapped[str]
    position: Mapped[int]
    anchor_x: Mapped[float] = mapped_column(Float)
    anchor_y: Mapped[float] = mapped_column(Float)


class MapLayout(Row):
    __tablename__ = "map_layouts"

    version: Mapped[int]
    parameters: Mapped[Json]


class MapPosition(Row):
    __tablename__ = "map_positions"

    node_id: Mapped[uuid.UUID] = mapped_column(_fk("nodes.id"))
    layout_id: Mapped[uuid.UUID] = mapped_column(_fk("map_layouts.id"))
    # Null for the concept's own position; a life area for an echo of it there.
    area: Mapped[str | None]
    # The band it was placed in (0 core, 1 middle, 2 rim); null for the owner's own concept.
    band: Mapped[int | None]
    x: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)
    placed_at: Mapped[datetime.datetime] = mapped_column(server_default=func.now())
