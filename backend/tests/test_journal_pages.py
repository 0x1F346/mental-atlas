"""A photographed page as a journal entry: read by the image reader, checked by the
owner, and only then sent to the atlas. Invented data only; no live call."""

import base64
import dataclasses
import subprocess
import sys
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError

from atlas.db.models import Job, JournalEntry, MediaFile, Node, ProviderCall, Statement
from atlas.db.session import user_session
from atlas.journal import pages
from atlas.pipeline.prompts import load_prompt
from atlas.providers import metering
from atlas.providers.anthropic_image import ASK, MAX_ENCODED_BYTES, AnthropicImageReader
from atlas.providers.base import ImageReadFailed, ImageReadRequest, Providers
from atlas.providers.fakes import DEFAULT_PAGE_TEXT, FakeImageReader
from atlas.settings import get_settings
from tests.conftest import run_pipeline
from tests.test_conversation_model import StubClient, final, status_error

API = "/api/v1"
# Not a real picture: the fake reader never looks at it.
IMAGE = b"\xff\xd8\xff\xe0 an invented page \xff\xd9"


@pytest.fixture
def page(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> dict[str, Any]:
    created = signed_in.post(f"{API}/journal", json={"way": "page", "content_type": "image/jpeg"})
    assert created.status_code == 201, created.json()
    entry: dict[str, Any] = created.json()
    providers.blobs.put(pages.page_key(account[0], uuid.UUID(entry["id"])), IMAGE, "image/jpeg")
    return entry


def with_reader(providers: Providers, reader: FakeImageReader) -> Providers:
    return dataclasses.replace(providers, image_reader=reader)


def test_a_page_is_read_checked_by_the_owner_and_reaches_the_atlas(
    signed_in: TestClient,
    providers: Providers,
    account: tuple[uuid.UUID, str],
    page: dict[str, Any],
) -> None:
    assert page["way"] == "page" and page["page_status"] == "waiting"
    assert page["page_url"] is None and page["body"] == ""
    assert page["upload"]["url"] and page["upload"]["headers"] == {"Content-Type": "image/jpeg"}

    asked = signed_in.post(f"{API}/journal/{page['id']}/read")
    assert asked.status_code == 200, asked.json()
    assert asked.json()["page_status"] == "reading" and asked.json()["page_url"]
    # Asking twice queues one reading.
    assert signed_in.post(f"{API}/journal/{page['id']}/read").status_code == 200
    with user_session(account[0]) as session:
        assert session.scalar(select(func.count()).select_from(Job)) == 1
    # Nothing can be sent while the page is being read.
    early = signed_in.post(f"{API}/journal/{page['id']}/finish")
    assert early.status_code == 409 and early.json()["error"]["code"] == "page_being_read"

    run_pipeline(providers)
    reader = providers.image_reader
    assert isinstance(reader, FakeImageReader)
    (request,) = reader.requests
    settings = get_settings()
    assert request.model == (settings.image_reader_model or settings.extraction_model)
    assert request.system == load_prompt("read_page", 1)
    assert request.image == IMAGE and request.media_type == "image/jpeg"

    read = signed_in.get(f"{API}/journal/{page['id']}").json()
    assert read["page_status"] == "read" and read["body"] == DEFAULT_PAGE_TEXT
    assert read["source_id"] is None, "nothing is sent before the owner has checked the text"
    with user_session(account[0]) as session:
        assert session.scalar(select(func.count()).select_from(Statement)) == 0
        (call,) = session.scalars(select(ProviderCall))
        assert call.purpose == "read_page" and call.source_id is None
    again = signed_in.post(f"{API}/journal/{page['id']}/read")
    assert again.status_code == 409 and again.json()["error"]["code"] == "page_already_read"

    # The owner corrects a word the reader got wrong, then says it is done.
    checked = DEFAULT_PAGE_TEXT.replace("Monday", "Tuesday")
    saved = signed_in.put(f"{API}/journal/{page['id']}", json={"body": checked})
    assert saved.status_code == 200
    done = signed_in.post(f"{API}/journal/{page['id']}/finish")
    assert done.status_code == 200, done.json()
    source_id = done.json()["source_id"]
    assert done.json()["source_kind"] == "journal" and done.json()["page_url"]
    run_pipeline(providers)

    transcript = signed_in.get(f"{API}/sources/{source_id}/transcript").json()
    assert "\n\n".join(s["text"] for s in transcript["segments"]).replace("\n\n", "\n") == checked
    with user_session(account[0]) as session:
        assert session.scalar(select(func.count()).select_from(Statement))
        assert session.scalar(select(func.count()).select_from(Node).where(~Node.is_system))
        entry = session.get(JournalEntry, uuid.UUID(page["id"]))
        assert entry is not None
        # The reading is kept as it came, apart from what the owner made of it.
        assert entry.read_text == DEFAULT_PAGE_TEXT and entry.body == checked
        assert entry.read_prompt_version == "read_page_v1" and entry.read_model
        media = session.scalars(
            select(MediaFile).where(MediaFile.source_id == uuid.UUID(source_id))
        ).all()
        assert sorted(m.role for m in media) == ["original", "page"]
    assert len(reader.requests) == 1


def test_deleting_the_source_deletes_the_page_image(
    signed_in: TestClient,
    providers: Providers,
    account: tuple[uuid.UUID, str],
    page: dict[str, Any],
) -> None:
    key = pages.page_key(account[0], uuid.UUID(page["id"]))
    signed_in.post(f"{API}/journal/{page['id']}/read")
    run_pipeline(providers)
    source_id = signed_in.post(f"{API}/journal/{page['id']}/finish").json()["source_id"]
    run_pipeline(providers)
    assert providers.blobs.head(key) is not None
    assert signed_in.delete(f"{API}/sources/{source_id}").status_code in (200, 204)
    run_pipeline(providers)
    assert providers.blobs.head(key) is None
    assert signed_in.get(f"{API}/journal/{page['id']}").status_code == 404


def test_discarding_a_page_draft_deletes_its_image(
    signed_in: TestClient,
    providers: Providers,
    account: tuple[uuid.UUID, str],
    page: dict[str, Any],
) -> None:
    key = pages.page_key(account[0], uuid.UUID(page["id"]))
    signed_in.post(f"{API}/journal/{page['id']}/read")
    assert signed_in.delete(f"{API}/journal/{page['id']}").status_code == 204
    assert providers.blobs.head(key) is None
    # The reading that was queued finds nothing to read and asks no one.
    run_pipeline(providers)
    reader = providers.image_reader
    assert isinstance(reader, FakeImageReader) and reader.requests == []


@pytest.mark.parametrize("found", ["", "  [no text]  "])
def test_a_page_with_nothing_to_read_fails_and_the_owner_can_type_it(
    signed_in: TestClient, providers: Providers, page: dict[str, Any], found: str
) -> None:
    signed_in.post(f"{API}/journal/{page['id']}/read")
    run_pipeline(with_reader(providers, FakeImageReader(text=found)))
    failed = signed_in.get(f"{API}/journal/{page['id']}").json()
    assert failed["page_status"] == "failed" and failed["page_error"] == "page_unreadable"
    assert failed["body"] == ""
    typed = signed_in.put(f"{API}/journal/{page['id']}", json={"body": "An invented line."})
    assert typed.status_code == 200
    done = signed_in.post(f"{API}/journal/{page['id']}/finish")
    assert done.status_code == 200 and done.json()["source_kind"] == "journal"


def test_a_failed_reading_can_be_tried_again(
    signed_in: TestClient, providers: Providers, page: dict[str, Any]
) -> None:
    signed_in.post(f"{API}/journal/{page['id']}/read")
    run_pipeline(with_reader(providers, FakeImageReader(fail=ImageReadFailed("model_refused"))))
    failed = signed_in.get(f"{API}/journal/{page['id']}").json()
    assert failed["page_status"] == "failed" and failed["page_error"] == "model_refused"
    again = signed_in.post(f"{API}/journal/{page['id']}/read")
    assert again.status_code == 200 and again.json()["page_status"] == "reading"
    assert again.json()["page_error"] is None
    run_pipeline(providers)
    assert signed_in.get(f"{API}/journal/{page['id']}").json()["page_status"] == "read"


def test_a_passing_failure_is_tried_again_by_the_worker(
    signed_in: TestClient,
    providers: Providers,
    account: tuple[uuid.UUID, str],
    page: dict[str, Any],
) -> None:
    signed_in.post(f"{API}/journal/{page['id']}/read")
    busy = FakeImageReader(fail=ImageReadFailed("model_unavailable", retryable=True))
    run_pipeline(with_reader(providers, busy))
    assert signed_in.get(f"{API}/journal/{page['id']}").json()["page_status"] == "reading"
    with user_session(account[0]) as session:
        job = session.scalars(select(Job)).one()
        assert job.status == "queued" and job.error == "model_unavailable"


def test_what_cannot_be_read_is_refused_before_anything_is_asked(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    wrong = signed_in.post(f"{API}/journal", json={"way": "page", "content_type": "image/heic"})
    assert wrong.status_code == 415
    assert signed_in.post(f"{API}/journal", json={"way": "page"}).status_code == 422
    assert (
        signed_in.post(
            f"{API}/journal", json={"way": "written", "content_type": "image/png"}
        ).status_code
        == 422
    )
    written = signed_in.post(f"{API}/journal", json={}).json()
    none = signed_in.post(f"{API}/journal/{written['id']}/read")
    assert none.status_code == 422 and none.json()["error"]["code"] == "entry_has_no_page"

    created = signed_in.post(f"{API}/journal", json={"way": "page", "content_type": "image/png"})
    entry = created.json()
    missing = signed_in.post(f"{API}/journal/{entry['id']}/read")
    assert missing.status_code == 409 and missing.json()["error"]["code"] == "page_missing"
    key = pages.page_key(account[0], uuid.UUID(entry["id"]))
    providers.blobs.put(key, b"0" * (pages.MAX_PAGE_BYTES + 1), "image/png")
    large = signed_in.post(f"{API}/journal/{entry['id']}/read")
    assert large.status_code == 413 and large.json()["error"]["code"] == "page_too_large"
    assert providers.blobs.head(key) is None
    reader = providers.image_reader
    assert isinstance(reader, FakeImageReader) and reader.requests == []


def test_the_database_ties_a_page_to_its_way(user_id: uuid.UUID) -> None:
    with pytest.raises(DBAPIError), user_session(user_id) as session:
        session.add(JournalEntry(user_id=user_id, way="written", page_key="x", read_status="read"))
        session.flush()
    with pytest.raises(DBAPIError), user_session(user_id) as session:
        session.add(JournalEntry(user_id=user_id, way="page"))
        session.flush()


# --- The Claude adapter, against a stub client -------------------------------


def reading(**more: Any) -> ImageReadRequest:
    return ImageReadRequest(
        model="invented-model",
        system="Copy out the page.",
        image=IMAGE,
        media_type="image/jpeg",
        **more,
    )


def test_the_adapter_sends_the_image_before_the_question_and_meters_the_call() -> None:
    client = StubClient([], final("An invented line."))
    with metering.collecting() as uses:
        result = AnthropicImageReader(None, client=client).read(reading())
    assert result.text == "An invented line." and result.model == "invented-model-0001"
    (call,) = client.calls
    assert call["model"] == "invented-model" and call["system"] == "Copy out the page."
    image, question = call["messages"][0]["content"]
    assert image == {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": "image/jpeg",
            "data": base64.standard_b64encode(IMAGE).decode("ascii"),
        },
    }
    assert question == {"type": "text", "text": ASK}
    assert [(use.provider, use.purpose, use.input_tokens) for use in uses] == [
        ("anthropic", "read_page", 40)
    ]


@pytest.mark.parametrize(
    ("stop_reason", "code"),
    [("refusal", "model_refused"), ("max_tokens", "model_output_truncated")],
)
def test_a_declined_or_cut_off_reading_fails_and_is_still_metered(
    stop_reason: str, code: str
) -> None:
    client = StubClient([], final("Half a", stop_reason))
    with metering.collecting() as uses, pytest.raises(ImageReadFailed) as raised:
        AnthropicImageReader(None, client=client).read(reading())
    assert raised.value.code == code and not raised.value.retryable
    assert len(uses) == 1


@pytest.mark.parametrize(
    ("status", "code", "retryable"),
    [
        (401, "model_auth_failed", False),
        (429, "model_unavailable", True),
        (529, "model_unavailable", True),
        (400, "model_rejected_request", False),
    ],
)
def test_provider_errors_become_codes(status: int, code: str, retryable: bool) -> None:
    client = StubClient([], fail=status_error(status))
    with pytest.raises(ImageReadFailed) as raised:
        AnthropicImageReader(None, client=client).read(reading())
    assert (raised.value.code, raised.value.retryable) == (code, retryable)


def test_an_image_the_provider_would_refuse_is_never_sent() -> None:
    client = StubClient([], final("unused"))
    reader = AnthropicImageReader(None, client=client)
    with pytest.raises(ImageReadFailed) as raised:
        reader.read(dataclasses.replace(reading(), media_type="image/heic"))
    assert raised.value.code == "image_type_unsupported"
    with pytest.raises(ImageReadFailed) as raised:
        reader.read(dataclasses.replace(reading(), image=b"0" * MAX_ENCODED_BYTES))
    assert raised.value.code == "image_too_large"
    assert client.calls == []
    assert pages.MAX_PAGE_BYTES * 4 / 3 < MAX_ENCODED_BYTES


@pytest.mark.parametrize("module", ["atlas.worker", "atlas.api.app", "atlas.journal.pages"])
def test_each_entry_point_imports_on_its_own(module: str) -> None:
    """The worker and the API start in their own processes, each importing in its own
    order; a circular import shows only there."""
    done = subprocess.run(
        [sys.executable, "-c", f"import {module}"], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr[-400:]
