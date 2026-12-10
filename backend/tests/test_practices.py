"""Practices and their sessions (M24). Invented data only."""

import threading
import time
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.models import Practice, PracticeSession, Source
from atlas.db.session import user_session
from atlas.practices import built_in, library, sessions
from atlas.providers.base import Providers

API = "/api/v1"
LINK = {"title": "Body scan", "url": "https://app.invalid/body-scan", "kind": "meditation"}


def _link(client: TestClient, **body: Any) -> Any:
    made = client.post(f"{API}/practices", json={**LINK, **body})
    assert made.status_code == 201, made.json()["error"]["code"]
    return made.json()


def _start(client: TestClient, practice_id: str, **body: Any) -> Any:
    made = client.post(f"{API}/practice-sessions", json={"practice_id": practice_id, **body})
    assert made.status_code == 201, made.json()["error"]["code"]
    return made.json()


def _check_in(client: TestClient) -> str:
    made = client.post(f"{API}/check-ins", json={"mood": 3, "energy": 2})
    assert made.status_code == 201
    return str(made.json()["id"])


def _mine(client: TestClient) -> list[dict[str, Any]]:
    """The practices the owner added, without the built-in set."""
    listed = client.get(f"{API}/practices").json()["practices"]
    return [row for row in listed if row["origin"] != "built_in"]


def test_practices_need_sign_in_and_the_csrf_token(
    client: TestClient, signed_in: TestClient
) -> None:
    del signed_in.headers["x-csrf-token"]
    assert signed_in.post(f"{API}/practices", json=LINK).status_code == 403
    signed_in.cookies.clear()
    assert client.get(f"{API}/practices").status_code == 401
    assert client.get(f"{API}/practice-sessions").status_code == 401


def test_a_link_to_the_owners_own_app_is_kept_and_can_be_corrected(signed_in: TestClient) -> None:
    made = _link(signed_in, title="  Body   scan ", minutes=20)
    assert made["title"] == "Body scan" and made["origin"] == "link" and made["status"] == "ready"
    assert made["url"] == LINK["url"] and made["minutes"] == 20 and made["script"] == ""
    edited = signed_in.patch(
        f"{API}/practices/{made['id']}", json={"minutes": 10, "kind": "guided"}
    )
    assert edited.status_code == 200 and edited.json()["minutes"] == 10
    assert [row["kind"] for row in _mine(signed_in)] == ["guided"]
    for body, code in (
        ({"url": "javascript:alert(1)"}, "link_invalid"),
        ({"url": "app.invalid/x"}, "link_invalid"),
        ({"title": "   "}, "title_empty"),
        ({"script": "Some words"}, "not_generated"),
    ):
        refused = signed_in.patch(f"{API}/practices/{made['id']}", json=body)
        assert refused.status_code in (409, 422) and refused.json()["error"]["code"] == code
    assert signed_in.patch(f"{API}/practices/{made['id']}", json={}).status_code == 422
    assert signed_in.post(f"{API}/practices", json={**LINK, "minutes": 0}).status_code == 422
    assert signed_in.delete(f"{API}/practices/{made['id']}").status_code == 204
    assert _mine(signed_in) == []
    assert signed_in.delete(f"{API}/practices/{made['id']}").status_code == 404


def test_a_link_typed_with_capitals_is_kept_in_lower_case(signed_in: TestClient) -> None:
    """A phone's keyboard writes "Https://". The link is kept, not refused by the table."""
    made = _link(signed_in, url="Https://App.Invalid/Body-Scan?Step=One")
    assert made["url"] == "https://app.invalid/Body-Scan?Step=One"
    plain = _link(signed_in, title="Another", url="HTTP://app.invalid/other")
    assert plain["url"] == "http://app.invalid/other"


def test_a_session_records_start_end_and_a_check_in_before_and_after(
    signed_in: TestClient,
) -> None:
    practice = _link(signed_in)
    before = _check_in(signed_in)
    started = _start(signed_in, practice["id"], before_check_in_id=before)
    assert started["ended_at"] is None and started["before_check_in_id"] == before
    after = _check_in(signed_in)
    ended = signed_in.patch(
        f"{API}/practice-sessions/{started['id']}", json={"end": True, "after_check_in_id": after}
    )
    assert ended.status_code == 200
    body = ended.json()
    assert body["ended_at"] >= body["started_at"] and body["after_check_in_id"] == after
    assert body["note_source_id"] is None
    # Ending again changes nothing.
    again = signed_in.patch(f"{API}/practice-sessions/{started['id']}", json={"end": True})
    assert again.json()["ended_at"] == body["ended_at"]
    listed = signed_in.get(f"{API}/practice-sessions", params={"practice_id": practice["id"]})
    assert [row["id"] for row in listed.json()["sessions"]] == [started["id"]]
    missing = signed_in.patch(
        f"{API}/practice-sessions/{started['id']}", json={"after_check_in_id": str(uuid.uuid4())}
    )
    assert missing.status_code == 404
    assert _start_refused(signed_in, str(uuid.uuid4())) == 404


def _start_refused(client: TestClient, practice_id: str) -> int:
    return client.post(f"{API}/practice-sessions", json={"practice_id": practice_id}).status_code


def test_a_note_becomes_a_source_of_kind_note_written_once(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    practice = _link(signed_in)
    started = _start(signed_in, practice["id"])
    noted = signed_in.patch(
        f"{API}/practice-sessions/{started['id']}",
        json={"end": True, "note": "  My shoulders came down a little.  "},
    )
    assert noted.status_code == 200
    source_id = noted.json()["note_source_id"]
    with user_session(account[0]) as session:
        source = session.get(Source, uuid.UUID(source_id))
        assert source is not None
        assert source.kind == "note" and source.title == "Practice note"
    again = signed_in.patch(f"{API}/practice-sessions/{started['id']}", json={"note": "More."})
    assert again.status_code == 409 and again.json()["error"]["code"] == "note_exists"
    # The note is on the list of sources, as a note.
    listed = signed_in.get(f"{API}/sources").json()
    assert [row["kind"] for row in listed if row["id"] == source_id] == ["note"]


def test_a_note_cannot_be_uploaded_as_a_source(signed_in: TestClient) -> None:
    refused = signed_in.post(
        f"{API}/sources",
        json={"kind": "note", "title": "x", "occurred_at": "2027-02-01T10:00:00Z", "text": "x"},
    )
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "kind_not_uploadable"


def test_removing_a_practice_removes_its_sessions_and_keeps_the_note(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    practice = _link(signed_in)
    started = _start(signed_in, practice["id"])
    noted = signed_in.patch(
        f"{API}/practice-sessions/{started['id']}", json={"end": True, "note": "A few words."}
    ).json()
    assert signed_in.delete(f"{API}/practices/{practice['id']}").status_code == 204
    with user_session(account[0]) as session:
        assert session.scalars(select(PracticeSession)).all() == []
        assert session.get(Source, uuid.UUID(noted["note_source_id"])) is not None


def test_one_owner_never_sees_anothers_practices(
    signed_in: TestClient, other_user_id: uuid.UUID
) -> None:
    practice = _link(signed_in)
    _start(signed_in, practice["id"])
    with user_session(other_user_id) as session:
        assert library.listing(session) == []
        assert sessions.listing(session) == []


def test_the_built_in_set_is_there_once_and_stays_as_it_is(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    first = signed_in.get(f"{API}/practices").json()["practices"]
    again = signed_in.get(f"{API}/practices").json()["practices"]
    assert [row["id"] for row in first] == [row["id"] for row in again]
    assert {row["title"] for row in first} == {one.title for one in built_in.SET}
    assert all(row["origin"] == "built_in" and row["status"] == "ready" for row in first)
    assert all(row["script"] and row["minutes"] and row["url"] is None for row in first)
    one = first[0]["id"]
    for body in ({"title": "Mine now"}, {"minutes": 3}):
        changed = signed_in.patch(f"{API}/practices/{one}", json=body)
        assert changed.status_code == 409 and changed.json()["error"]["code"] == "built_in_fixed"
    assert signed_in.delete(f"{API}/practices/{one}").status_code == 409
    # A session can be held on one.
    assert _start(signed_in, one)["practice_id"] == one
    # The owner's own come after the built-in ones.
    _link(signed_in, title="Aardvark app")
    listed = signed_in.get(f"{API}/practices").json()["practices"]
    assert [row["origin"] for row in listed] == ["built_in"] * len(built_in.SET) + ["link"]


def test_two_first_visits_at_once_make_the_built_in_set_once(
    account: tuple[uuid.UUID, str],
) -> None:
    """The page asks for the list twice as it opens. The second request waits for the
    first and then finds the set made; it is not answered with a server error."""
    user_id = account[0]
    failed: list[BaseException] = []

    def second_visit() -> None:
        try:
            with user_session(user_id) as session:
                built_in.ensure(session, user_id)
        except BaseException as error:
            failed.append(error)

    with user_session(user_id) as session:
        built_in.ensure(session, user_id)
        visit = threading.Thread(target=second_visit)
        visit.start()
        time.sleep(0.5)  # The second visit is now waiting on the first one's rows.
    visit.join(timeout=10)
    assert not visit.is_alive() and failed == []
    with user_session(user_id) as session:
        keys = list(session.scalars(select(Practice.built_in_key)))
    assert len(keys) == len(built_in.SET) and set(keys) == {one.key for one in built_in.SET}


def test_a_built_in_script_reworded_in_code_is_reworded_in_the_library(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    signed_in.get(f"{API}/practices")
    with user_session(account[0]) as session:
        row = session.scalars(select(Practice).where(Practice.built_in_key == "one_minute")).one()
        row.script = "An earlier wording."
    listed = signed_in.get(f"{API}/practices").json()["practices"]
    found = next(row for row in listed if row["title"] == "One minute")
    assert found["script"] == built_in.BY_KEY["one_minute"].script


def test_no_built_in_practice_tells_the_owner_to_hold_their_breath_or_makes_a_claim() -> None:
    for one in built_in.SET:
        words = one.script.lower()
        assert "stop" in words or "carry on" in words
        for claim in ("cure", "treat", "heal", "anxiety", "depress", "trauma", "hold your breath"):
            assert claim not in words, (one.key, claim)
