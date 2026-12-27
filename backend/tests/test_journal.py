"""The journal: a draft saves as it is written and reaches the atlas only as a source.
Invented data only."""

import datetime
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from atlas.companion import guard
from atlas.companion.session import companion_session
from atlas.db.models import Job, JournalEntry, MediaFile, Node, Source, Statement
from atlas.db.session import user_session
from atlas.domain.generated.vocabulary import SourceKind
from atlas.journal import prompt as journal_prompt
from atlas.providers.base import Providers
from atlas.providers.fakes import FakeExtractionModel, ScriptedConversationModel
from atlas.review.modes import ReviewMode, set_review_modes
from tests.conftest import run_pipeline
from tests.test_greeting import met, model_of, talked
from tests.test_ingestion import JOURNAL

API = "/api/v1"


def add_source(session: Session, user_id: uuid.UUID, kind: str) -> uuid.UUID:
    source = Source(
        user_id=user_id,
        kind=kind,
        title="Invented",
        occurred_at=datetime.datetime(2026, 3, 2, tzinfo=datetime.UTC),
    )
    session.add(source)
    session.flush()
    return source.id


def start(client: TestClient, **body: object) -> dict[str, object]:
    created = client.post(f"{API}/journal", json=body)
    assert created.status_code == 201, created.json()
    return created.json()  # type: ignore[no-any-return]


def test_the_journal_requires_sign_in_and_the_csrf_token(
    client: TestClient, signed_in: TestClient
) -> None:
    del signed_in.headers["x-csrf-token"]
    assert signed_in.post(f"{API}/journal", json={}).status_code == 403
    signed_in.cookies.clear()
    assert client.get(f"{API}/journal").status_code == 401


def test_a_draft_is_saved_as_it_is_written_and_nothing_is_queued(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    entry = start(signed_in)
    assert entry["way"] == "written" and entry["body"] == "" and entry["finished_at"] is None
    url = f"{API}/journal/{entry['id']}"

    first = signed_in.put(url, json={"body": "I felt dread"}).json()
    second = signed_in.put(url, json={"body": JOURNAL, "title": "  Monday  "}).json()
    assert second["body"] == JOURNAL and second["title"] == "Monday"
    assert second["updated_at"] >= first["updated_at"]
    # A save that leaves the text out keeps it.
    dated = signed_in.put(url, json={"occurred_at": "2026-03-02T18:00:00+00:00"}).json()
    assert dated["body"] == JOURNAL and dated["title"] == "Monday"
    assert datetime.datetime.fromisoformat(dated["occurred_at"]) == datetime.datetime(
        2026, 3, 2, 18, tzinfo=datetime.UTC
    )
    assert signed_in.get(url).json() == dated

    # A draft is no source, queues nothing and asks no model.
    assert signed_in.get(f"{API}/sources").json() == []
    with user_session(account[0]) as session:
        assert session.scalar(select(func.count()).select_from(Job)) == 0
    assert isinstance(providers.extraction, FakeExtractionModel)
    assert providers.extraction.calls == []
    assert isinstance(providers.conversation, ScriptedConversationModel)
    assert providers.conversation.requests == []


def test_the_list_is_newest_first_with_opening_words(signed_in: TestClient) -> None:
    long = "word " * 80
    start(signed_in, body="An older one.", occurred_at="2026-03-01T08:00:00Z")
    start(signed_in, body=long, occurred_at="2026-03-03T08:00:00Z")
    listed = signed_in.get(f"{API}/journal").json()["entries"]
    assert [row["occurred_at"][8:10] for row in listed] == ["03", "01"]
    assert listed[1]["excerpt"] == "An older one."
    assert len(listed[0]["excerpt"]) <= 160 and listed[0]["excerpt"].endswith("…")
    assert "body" not in listed[0]


def test_a_finished_entry_becomes_a_journal_source_and_reaches_the_atlas(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    at = "2026-03-02T18:00:00+00:00"
    entry = start(signed_in, body=f"\n{JOURNAL}\n\n", occurred_at=at)
    done = signed_in.post(f"{API}/journal/{entry['id']}/finish")
    assert done.status_code == 200, done.json()
    finished = done.json()
    source_id = finished["source_id"]
    assert source_id and finished["finished_at"] and finished["source_kind"] == "journal"
    run_pipeline(providers)

    source = signed_in.get(f"{API}/sources/{source_id}").json()
    assert source["kind"] == "journal" and source["status"] == "ready"
    assert source["title"] == "Journal entry"
    assert datetime.datetime.fromisoformat(source["occurred_at"]) == (
        datetime.datetime.fromisoformat(at)
    )
    transcript = signed_in.get(f"{API}/sources/{source_id}/transcript").json()
    assert [speaker["role"] for speaker in transcript["speakers"]] == ["self"]
    assert "\n\n".join(s["text"] for s in transcript["segments"]) == JOURNAL
    with user_session(account[0]) as session:
        assert session.scalar(select(func.count()).select_from(Statement))
        assert session.scalar(select(func.count()).select_from(Node).where(~Node.is_system))
    listed = signed_in.get(f"{API}/journal").json()["entries"]
    assert listed[0]["source_status"] == "ready"


def test_with_review_on_an_entry_nothing_was_found_in_does_not_wait(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    # Nothing to decide, so nothing to wait for (D-141).
    with user_session(account[0]) as session:
        set_review_modes(session, account[0], {SourceKind.JOURNAL: ReviewMode.ALWAYS})
    model = providers.extraction
    assert isinstance(model, FakeExtractionModel)
    model.handlers = {**model.handlers, "statements": lambda request: {"statements": []}}
    entry = start(signed_in, body="An invented line with nothing in it.")
    signed_in.post(f"{API}/journal/{entry['id']}/finish")
    run_pipeline(providers)
    assert signed_in.get(f"{API}/journal/{entry['id']}").json()["source_status"] == "ready"
    assert signed_in.get(f"{API}/review").json() == []


def test_with_review_on_a_finished_entry_waits_for_the_owner(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    with user_session(account[0]) as session:
        set_review_modes(session, account[0], {SourceKind.JOURNAL: ReviewMode.ALWAYS})
    entry = start(signed_in, body=JOURNAL)
    signed_in.post(f"{API}/journal/{entry['id']}/finish")
    run_pipeline(providers)
    assert signed_in.get(f"{API}/journal/{entry['id']}").json()["source_status"] == "needs_review"
    with user_session(account[0]) as session:
        assert session.scalar(select(func.count()).select_from(Statement)) == 0
        assert session.scalar(select(func.count()).select_from(Node).where(~Node.is_system)) == 0


def test_a_finished_entry_cannot_be_changed_finished_again_or_discarded(
    signed_in: TestClient,
) -> None:
    entry = start(signed_in, body=JOURNAL, title="Kept")
    url = f"{API}/journal/{entry['id']}"
    assert signed_in.post(f"{url}/finish").status_code == 200
    for response in (
        signed_in.put(url, json={"body": "Something else entirely."}),
        signed_in.post(f"{url}/finish"),
        signed_in.delete(url),
    ):
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "entry_finished"
    assert signed_in.get(url).json()["body"] == JOURNAL
    assert len(signed_in.get(f"{API}/sources").json()) == 1


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"body": "a private line " + "x" * 200_000}, "entry_too_long"),
        ({"occurred_at": "2026-03-02T07:30:00"}, "date_needs_zone"),
        ({"title": "a private title " + "x" * 200}, "invalid_request"),
    ],
)
def test_a_save_that_cannot_be_kept_is_refused_without_echoing_it(
    signed_in: TestClient, change: dict[str, object], code: str
) -> None:
    entry = start(signed_in, body="As it was.")
    response = signed_in.put(f"{API}/journal/{entry['id']}", json=change)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code
    assert "private" not in response.text
    assert signed_in.get(f"{API}/journal/{entry['id']}").json()["body"] == "As it was."


def test_an_empty_entry_cannot_be_sent_and_a_draft_can_be_discarded(
    signed_in: TestClient,
) -> None:
    entry = start(signed_in, body="  \n ")
    url = f"{API}/journal/{entry['id']}"
    refused = signed_in.post(f"{url}/finish")
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "entry_empty"
    assert signed_in.get(f"{API}/sources").json() == []
    assert signed_in.delete(url).status_code == 204
    assert signed_in.get(url).status_code == 404
    assert signed_in.get(f"{API}/journal").json()["entries"] == []


def test_the_same_words_twice_are_two_entries(signed_in: TestClient) -> None:
    sources = []
    for _ in range(2):
        entry = start(signed_in, body="Tired today.")
        done = signed_in.post(f"{API}/journal/{entry['id']}/finish")
        assert done.status_code == 200
        sources.append(done.json()["source_id"])
    assert sources[0] != sources[1]


def test_deleting_the_source_takes_the_entry_with_it(
    signed_in: TestClient, providers: Providers
) -> None:
    entry = start(signed_in, body=JOURNAL)
    source_id = signed_in.post(f"{API}/journal/{entry['id']}/finish").json()["source_id"]
    run_pipeline(providers)
    assert signed_in.delete(f"{API}/sources/{source_id}").status_code == 204
    assert signed_in.get(f"{API}/journal").json()["entries"] == []


def test_one_users_journal_is_invisible_to_another(
    signed_in: TestClient, other_user_id: uuid.UUID
) -> None:
    with user_session(other_user_id) as session:
        theirs = JournalEntry(user_id=other_user_id, way="written", body="Theirs.")
        session.add(theirs)
        session.flush()
        their_id = theirs.id
    assert signed_in.get(f"{API}/journal").json()["entries"] == []
    assert signed_in.get(f"{API}/journal/{their_id}").status_code == 404
    assert signed_in.put(f"{API}/journal/{their_id}", json={"body": "x"}).status_code == 404


def test_the_companion_role_cannot_read_or_write_the_journal(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    """A journal entry reaches Ljós only through the atlas, after the owner's review."""
    start(signed_in, body=JOURNAL)
    for statement in (
        "SELECT count(*) FROM journal_entries",
        "UPDATE journal_entries SET body = ''",
    ):
        with pytest.raises(DBAPIError), companion_session(account[0]) as session:
            session.execute(text(statement))


def test_the_database_holds_the_ways(user_id: uuid.UUID) -> None:
    with pytest.raises(DBAPIError), user_session(user_id) as session:
        session.add(JournalEntry(user_id=user_id, way="dictated by someone else"))
        session.flush()


# --- M14-T2: the guided entry ------------------------------------------------


def offered(client: TestClient) -> dict[str, str] | None:
    return client.get(f"{API}/journal").json()["prompt"]  # type: ignore[no-any-return]


def test_ljos_offers_nothing_before_the_first_meeting(signed_in: TestClient) -> None:
    assert offered(signed_in) is None
    refused = signed_in.post(f"{API}/journal", json={"way": "guided"})
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "no_prompt"
    assert signed_in.get(f"{API}/journal").json()["entries"] == []


def test_the_prompt_comes_from_an_open_thread_and_asks_no_model(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    met(account[0])
    talked(signed_in, providers, account[0], threads=["The audition result, due Friday."])
    asked = len(model_of(providers).requests)
    prompt = offered(signed_in)
    assert prompt == {
        "kind": "thread",
        "text": "Last time we left something open: the audition result, due Friday. "
        "Where does it stand now?",
    }
    entry = start(signed_in, way="guided")
    assert entry["way"] == "guided" and entry["prompt"] == prompt["text"]
    assert entry["body"] == ""
    assert len(model_of(providers).requests) == asked
    # Offered once: with an entry written from it, another line is offered.
    assert offered(signed_in) == {"kind": "open", "text": journal_prompt.OPEN_LINES[0]}


def test_without_a_thread_a_fixed_line_is_offered_and_they_take_turns(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    met(account[0])
    seen = []
    for _ in range(len(journal_prompt.OPEN_LINES) + 1):
        prompt = offered(signed_in)
        assert prompt is not None and prompt["kind"] == "open"
        seen.append(prompt["text"])
        assert start(signed_in, way="guided")["prompt"] == prompt["text"]
    lines = list(journal_prompt.OPEN_LINES)
    # Each in turn, then the one used longest ago again.
    assert seen == [*lines, lines[0]]


def test_no_prompt_reproaches_or_speaks_of_time_away() -> None:
    lines = [
        *journal_prompt.OPEN_LINES,
        journal_prompt.THREAD_LINE.format(thread="an invented thing"),
    ]
    for line in lines:
        assert not guard.reproaches(line), line


def test_a_client_cannot_supply_the_prompt(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    met(account[0])
    entry = start(signed_in, way="written", prompt="Words put in his mouth.")
    assert entry["prompt"] is None
    guided = signed_in.post(f"{API}/journal", json={"way": "guided", "prompt": "Mine."}).json()
    assert guided["prompt"] == journal_prompt.OPEN_LINES[0]


def test_the_prompt_is_kept_beside_the_entry_and_never_becomes_a_segment(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    """Only the owner's writing becomes segments; Ljós's words never become evidence."""
    met(account[0])
    entry = start(signed_in, way="guided")
    prompt = str(entry["prompt"])
    url = f"{API}/journal/{entry['id']}"
    signed_in.put(url, json={"body": JOURNAL})
    finished = signed_in.post(f"{url}/finish").json()
    assert finished["prompt"] == prompt
    run_pipeline(providers)

    source_id = finished["source_id"]
    assert signed_in.get(f"{API}/sources/{source_id}").json()["status"] == "ready"
    transcript = signed_in.get(f"{API}/sources/{source_id}/transcript").json()
    assert "\n\n".join(s["text"] for s in transcript["segments"]) == JOURNAL
    with user_session(account[0]) as session:
        media = session.scalars(select(MediaFile).where(MediaFile.source_id == source_id)).one()
        assert providers.blobs.get(media.storage_key).decode() == JOURNAL
        quotes = list(session.scalars(select(Statement.quote)))
        assert quotes and not any(prompt in quote or quote in prompt for quote in quotes)
    # Nothing the models were sent held his line.
    assert isinstance(providers.extraction, FakeExtractionModel)
    for call in providers.extraction.calls:
        assert all(prompt not in block.text for block in [*call.system, *call.user])


# --- M14-T3: the spoken entry ------------------------------------------------


def record_voice_note(
    client: TestClient,
    providers: Providers,
    user_id: uuid.UUID,
    audio: bytes,
    content_type: str = "audio/webm",
) -> str:
    """What the browser does with a recording: the voice note path, start to finish."""
    created = client.post(
        f"{API}/sources",
        json={
            "kind": "voice_note",
            "title": "Spoken entry",
            "occurred_at": "2026-03-02T18:00:00Z",
            "content_type": f"{content_type};codecs=opus",
        },
    )
    assert created.status_code == 201, created.json()
    source_id = str(created.json()["source"]["id"])
    assert created.json()["upload"]["headers"] == {"Content-Type": content_type}
    with user_session(user_id) as session:
        key = session.scalars(
            select(MediaFile.storage_key).where(MediaFile.source_id == uuid.UUID(source_id))
        ).one()
    providers.blobs.put(key, audio, content_type)
    assert client.post(f"{API}/sources/{source_id}/complete").status_code == 200
    return source_id


def test_a_recording_goes_through_the_voice_note_path_and_is_in_the_journal(
    signed_in: TestClient,
    providers: Providers,
    account: tuple[uuid.UUID, str],
    audio_bytes: bytes,
) -> None:
    source_id = record_voice_note(signed_in, providers, account[0], audio_bytes)
    entry = start(signed_in, way="spoken", source_id=source_id)
    assert entry["way"] == "spoken" and entry["source_id"] == source_id
    assert entry["finished_at"] and entry["body"] == "" and entry["source_kind"] == "voice_note"
    assert str(entry["occurred_at"]).startswith("2026-03-02T18:00:00")
    run_pipeline(providers)

    listed = signed_in.get(f"{API}/journal").json()["entries"]
    assert [row["source_status"] for row in listed] == ["ready"]
    source = signed_in.get(f"{API}/sources/{source_id}").json()
    assert source["kind"] == "voice_note" and source["duration_ms"]
    assert [stage["stage"] for stage in source["stages"]][:2] == ["media", "transcribe"]
    with user_session(account[0]) as session:
        assert session.scalar(select(func.count()).select_from(Statement))
        assert session.scalar(select(func.count()).select_from(Node).where(~Node.is_system))
    # It is sent already: there is nothing to edit, finish or discard here.
    url = f"{API}/journal/{entry['id']}"
    assert signed_in.put(url, json={"body": "x"}).status_code == 409
    assert signed_in.post(f"{url}/finish").status_code == 409
    assert signed_in.delete(url).status_code == 409


def test_a_spoken_entry_needs_a_voice_note_of_ones_own_and_only_once(
    signed_in: TestClient,
    providers: Providers,
    account: tuple[uuid.UUID, str],
    other_user_id: uuid.UUID,
    audio_bytes: bytes,
) -> None:
    def refused(body: dict[str, object]) -> tuple[int, str]:
        response = signed_in.post(f"{API}/journal", json=body)
        return response.status_code, response.json()["error"]["code"]

    assert refused({"way": "spoken"}) == (422, "invalid_request")
    assert refused({"way": "written", "source_id": str(uuid.uuid4())}) == (422, "invalid_request")
    assert refused({"way": "spoken", "source_id": str(uuid.uuid4())}) == (404, "source_not_found")
    with user_session(other_user_id) as session:
        theirs = add_source(session, other_user_id, "voice_note")
    assert refused({"way": "spoken", "source_id": str(theirs)}) == (404, "source_not_found")
    pasted = signed_in.post(
        f"{API}/sources",
        json={
            "kind": "journal",
            "title": "Pasted",
            "occurred_at": "2026-03-02T18:00:00Z",
            "text": "Hi.",
        },
    ).json()["source"]["id"]
    assert refused({"way": "spoken", "source_id": pasted}) == (422, "source_not_a_journal_entry")
    source_id = record_voice_note(signed_in, providers, account[0], audio_bytes)
    start(signed_in, way="spoken", source_id=source_id)
    assert refused({"way": "spoken", "source_id": source_id}) == (409, "entry_exists")
    assert len(signed_in.get(f"{API}/journal").json()["entries"]) == 1


def test_a_recording_added_as_a_file_is_in_the_journal(
    signed_in: TestClient,
    providers: Providers,
    account: tuple[uuid.UUID, str],
    audio_bytes: bytes,
) -> None:
    source_id = record_voice_note(signed_in, providers, account[0], audio_bytes, "audio/mp4")
    entry = start(signed_in, way="file", source_id=source_id)
    assert entry["way"] == "file" and entry["source_kind"] == "voice_note"
    assert entry["finished_at"] and entry["body"] == ""
    refused = signed_in.post(
        f"{API}/journal", json={"way": "file", "source_id": source_id, "body": "Invented."}
    )
    assert refused.status_code == 422
    assert signed_in.post(f"{API}/journal", json={"way": "spoken"}).status_code == 422
    assert (
        signed_in.post(
            f"{API}/journal", json={"way": "written", "source_id": source_id}
        ).status_code
        == 422
    )


def test_a_text_file_comes_in_as_a_draft_to_check_and_send(
    signed_in: TestClient, providers: Providers
) -> None:
    entry = start(signed_in, way="file", body=JOURNAL, title="An invented file")
    assert entry["way"] == "file" and entry["source_id"] is None and entry["body"] == JOURNAL
    done = signed_in.post(f"{API}/journal/{entry['id']}/finish")
    assert done.status_code == 200 and done.json()["source_kind"] == "journal"
    run_pipeline(providers)
    listed = signed_in.get(f"{API}/journal").json()["entries"]
    assert listed[0]["way"] == "file" and listed[0]["source_status"] == "ready"
    source = signed_in.get(f"{API}/sources/{done.json()['source_id']}").json()
    assert source["title"] == "An invented file"


def test_a_draft_with_nothing_in_it_is_not_listed_and_is_cleared_in_time(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    left, fresh = start(signed_in), start(signed_in, body=" \n ")
    kept = start(signed_in, body="An invented line.")
    listed = signed_in.get(f"{API}/journal").json()["entries"]
    assert [row["id"] for row in listed] == [kept["id"]]
    # One that may still stand open in a tab stays; one from days ago goes.
    with user_session(account[0]) as session:
        long_ago = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=3)
        session.execute(
            text("UPDATE journal_entries SET updated_at = :at WHERE id = ANY(:ids)"),
            {"at": long_ago, "ids": [left["id"], kept["id"]]},
        )
    start(signed_in)
    assert signed_in.get(f"{API}/journal/{left['id']}").status_code == 404
    assert signed_in.get(f"{API}/journal/{fresh['id']}").status_code == 200
    assert signed_in.get(f"{API}/journal/{kept['id']}").status_code == 200
