"""The library (M27; plan v2 section 9.10). Invented data only: every title, creator
and passage here is made up."""

import datetime
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from atlas.companion.session import companion_session
from atlas.db.models import Highlight, LibraryItem, MediaFile, Segment, Source, Statement
from atlas.db.session import user_session
from atlas.library import shelf
from atlas.providers.base import Providers
from atlas.providers.fakes import FakeExtractionModel, ScriptedConversationModel
from tests.conftest import run_pipeline

API = "/api/v1"
UTC = datetime.UTC
# The author's words, with a word found nowhere else.
PASSAGE = "The quillwort of the mind grows only in still water, wrote the invented author."
NOTE = "I felt tense reading this. I was worried that I never let anything be still."


def make(client: TestClient, **more: Any) -> dict[str, Any]:
    body = {"kind": "book", "title": "An Invented Book of Stillness", "creator": "A. N. Author"}
    made = client.post(f"{API}/library", json={**body, **more})
    assert made.status_code == 201, made.json()["error"]["code"]
    return dict(made.json())


def code(answer: Any) -> tuple[int, str]:
    return answer.status_code, answer.json()["error"]["code"]


def test_the_library_needs_sign_in_and_the_csrf_token(
    client: TestClient, signed_in: TestClient
) -> None:
    del signed_in.headers["x-csrf-token"]
    assert signed_in.post(f"{API}/library", json={"title": "Invented"}).status_code == 403
    signed_in.cookies.clear()
    assert client.get(f"{API}/library").status_code == 401
    assert client.get(f"{API}/recommendations").status_code == 401


def test_an_item_has_a_kind_a_state_and_the_owners_reason(signed_in: TestClient) -> None:
    made = make(signed_in, title="  An   Invented Book ", why="  A friend spoke of it. ")
    assert made["title"] == "An Invented Book" and made["why"] == "A friend spoke of it."
    assert (made["kind"], made["state"]) == ("book", "want")
    assert made["started_on"] is None and made["finished_on"] is None
    listed = signed_in.get(f"{API}/library").json()["items"]
    assert [row["id"] for row in listed] == [made["id"]]
    assert code(signed_in.post(f"{API}/library", json={"title": "  "})) == (422, "title_empty")
    assert signed_in.post(f"{API}/library", json={"title": "x", "kind": "game"}).status_code == 422
    assert code(signed_in.get(f"{API}/library/{uuid.uuid4()}")) == (404, "item_not_found")


def test_a_state_carries_its_day_and_the_owner_may_change_it(signed_in: TestClient) -> None:
    item = make(signed_in)["id"]
    today = datetime.datetime.now(UTC).date().isoformat()
    reading = signed_in.patch(f"{API}/library/{item}", json={"state": "reading"}).json()
    assert reading["state"] == "reading" and reading["started_on"] == today
    finished = signed_in.patch(f"{API}/library/{item}", json={"state": "finished"}).json()
    assert finished["finished_on"] == today
    moved = signed_in.patch(f"{API}/library/{item}", json={"started_on": "2026-01-05"}).json()
    assert moved["started_on"] == "2026-01-05" and moved["finished_on"] == today
    backwards = signed_in.patch(f"{API}/library/{item}", json={"finished_on": "2026-01-01"})
    assert code(backwards) == (422, "dates_backwards")
    aside = signed_in.patch(f"{API}/library/{item}", json={"state": "set_aside"}).json()
    assert aside["state"] == "set_aside" and aside["started_on"] == "2026-01-05"
    assert signed_in.patch(f"{API}/library/{item}", json={}).status_code == 422


# --- M27-T2: the author's words never reach the pipeline; the owner's note does -----


def _everything_stored(user_id: uuid.UUID, providers: Providers) -> str:
    """Every word the pipeline holds or was given: stored originals, transcript
    segments, statements, and what each model was sent."""
    held: list[str] = []
    with user_session(user_id) as session:
        for key in session.scalars(select(MediaFile.storage_key)):
            try:
                held.append(providers.blobs.get(key).decode("utf-8", "replace"))
            except Exception:
                continue
        held += [value or "" for value in session.scalars(select(Segment.text))]
        held += [value or "" for value in session.scalars(select(Statement.text))]
        held += [value or "" for value in session.scalars(select(Statement.quote))]
        held += [value or "" for value in session.scalars(select(Source.title))]
    assert isinstance(providers.extraction, FakeExtractionModel)
    for call in providers.extraction.calls:
        held += [block.text for block in [*call.system, *call.user]]
        held.append(repr(call.context))
    assert isinstance(providers.conversation, ScriptedConversationModel)
    for request in providers.conversation.requests:
        held += [part.text for part in request.system]
        held += [message.text for message in request.messages]
    return "\n".join(held)


def test_highlight_text_never_reaches_the_pipeline_and_the_owners_note_does(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    from tests.test_memory import say, start

    user_id = account[0]
    signed_in.put(f"{API}/settings/review", json={"modes": {"note": "off"}})
    item = make(signed_in)["id"]
    made = signed_in.post(
        f"{API}/library/{item}/highlights",
        json={"text": f"  {PASSAGE} ", "location": "p. 41", "note": NOTE},
    )
    assert made.status_code == 201
    highlight = made.json()
    assert highlight["text"] == PASSAGE and highlight["location"] == "p. 41"
    assert highlight["note_source_id"] is not None
    # A passage with no note of the owner's makes no source at all.
    bare = signed_in.post(f"{API}/library/{item}/highlights", json={"text": PASSAGE}).json()
    assert bare["note_source_id"] is None
    with user_session(user_id) as session:
        kinds = session.execute(select(Source.kind, Source.title)).all()
        assert [tuple(row) for row in kinds] == [("note", shelf.NOTE_TITLE)]

    run_pipeline(providers)
    # A conversation afterwards: nothing Ljós is given holds the passage either.
    say(signed_in, start(signed_in), "An invented line about reading in the evening.")

    stored = _everything_stored(user_id, providers)
    assert "quillwort" not in stored
    assert "invented author" not in stored
    # The owner's own words went through: they are the source, and statements came of them.
    assert "I felt tense reading this." in stored
    with user_session(user_id) as session:
        source = session.get(Source, uuid.UUID(highlight["note_source_id"]))
        assert source is not None and source.status == "ready"
        statements = session.scalars(
            select(Statement.quote).where(Statement.source_id == source.id)
        ).all()
        assert statements and all("quillwort" not in (quote or "") for quote in statements)
        # The passage is where it belongs, and only there.
        assert session.scalars(select(Highlight.text)).all() == [PASSAGE, PASSAGE]


def test_a_highlight_takes_one_note_and_outlives_nothing_but_its_item(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    item = make(signed_in)["id"]
    bare = signed_in.post(f"{API}/library/{item}/highlights", json={"text": PASSAGE}).json()
    assert code(signed_in.post(f"{API}/library/{item}/highlights", json={"text": "  "})) == (
        422,
        "highlight_empty",
    )
    at = f"{API}/library/{item}/highlights/{bare['id']}"
    assert code(signed_in.patch(at, json={"note": "  "})) == (422, "note_empty")
    noted = signed_in.patch(at, json={"note": NOTE})
    assert noted.status_code == 200 and noted.json()["note_source_id"] is not None
    assert code(signed_in.patch(at, json={"note": "Another invented line."})) == (
        409,
        "note_exists",
    )
    read = signed_in.get(f"{API}/library/{item}").json()
    assert read["highlight_count"] == 1 and read["highlights"][0]["text"] == PASSAGE
    assert signed_in.get(f"{API}/library").json()["items"][0]["highlight_count"] == 1
    other = make(signed_in, title="Another Invented Book")["id"]
    wrong = f"{API}/library/{other}/highlights/{bare['id']}"
    assert code(signed_in.delete(wrong)) == (404, "highlight_not_found")
    # Removing the item takes its highlights; the note, a source of its own, stays.
    assert signed_in.delete(f"{API}/library/{item}").status_code == 204
    with user_session(account[0]) as session:
        assert session.scalars(select(Highlight.id)).all() == []
        assert len(session.scalars(select(Source.id)).all()) == 1
        assert [row.title for row in session.scalars(select(LibraryItem))] == [
            "Another Invented Book"
        ]


def test_one_owner_never_sees_anothers_library(
    signed_in: TestClient, other_user_id: uuid.UUID
) -> None:
    item = make(signed_in)["id"]
    signed_in.post(f"{API}/library/{item}/highlights", json={"text": PASSAGE})
    with user_session(other_user_id) as session:
        assert shelf.listing(session) == []
        assert session.scalars(select(Highlight.id)).all() == []


def test_the_companion_role_reads_nothing_of_the_library(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    make(signed_in)
    with companion_session(account[0]) as session:
        for table in ("library_items", "highlights", "recommendations"):
            assert not session.scalar(
                text("SELECT has_table_privilege(current_user, :t, 'SELECT')"), {"t": table}
            )
            assert not session.scalar(
                text("SELECT has_any_column_privilege(current_user, :t, 'SELECT')"), {"t": table}
            )
