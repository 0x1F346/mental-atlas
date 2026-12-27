"""Signing in from the phone app, and its files through the API (D-181)."""

import time
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from atlas.api.file_links import FileLink, make_link, read_link
from atlas.cli import DEV_PASSWORD, _has_password, _set_password
from atlas.db.seed import LOCKED_PASSWORD_HASH
from atlas.providers.base import Providers
from atlas.settings import get_settings
from tests.conftest import PASSWORD

APP = "capacitor://localhost"


def app_sign_in(client: TestClient, email: str, device: str = "An invented phone") -> str:
    response = client.post(
        "/api/v1/auth/app/login", json={"email": email, "password": PASSWORD, "device": device}
    )
    assert response.status_code == 200, response.json()
    assert "set-cookie" not in response.headers
    return str(response.json()["token"])


@pytest.fixture
def phone(client: TestClient, account: tuple[uuid.UUID, str]) -> TestClient:
    client.headers["authorization"] = f"Bearer {app_sign_in(client, account[1])}"
    return client


def test_the_app_signs_in_with_a_token_and_needs_no_second_one(phone: TestClient) -> None:
    assert phone.get("/api/v1/auth/me").status_code == 200
    # A change needs no CSRF token: no browser adds this header by itself.
    assert (
        phone.put("/api/v1/settings", json={"review_modes": {}, "music": False}).status_code == 200
    )
    assert phone.post("/api/v1/auth/logout").status_code == 204
    assert phone.get("/api/v1/auth/me").status_code == 401


def test_a_cookie_still_needs_the_csrf_token(
    client: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    signed = client.post("/api/v1/auth/login", json={"email": account[1], "password": PASSWORD})
    assert signed.status_code == 200
    for headers in ({}, {"authorization": "Basic abc"}, {"authorization": "Bearer "}):
        refused = client.post("/api/v1/auth/logout", headers=headers)
        assert refused.json()["error"]["code"] == "csrf_failed"
    # A made-up token does not fall back on the cookie beside it.
    wrong = client.post("/api/v1/auth/logout", headers={"authorization": "Bearer made-up"})
    assert wrong.json()["error"]["code"] == "not_signed_in"


@pytest.mark.parametrize("device", ["", "   ", "x" * 61, "a\nb"])
def test_a_phone_has_a_plain_name(
    client: TestClient, account: tuple[uuid.UUID, str], device: str
) -> None:
    body = {"email": account[1], "password": PASSWORD, "device": device}
    assert client.post("/api/v1/auth/app/login", json=body).status_code == 422


def test_guessing_from_the_app_is_limited_as_in_a_browser(
    client: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    body = {"email": account[1], "password": "wrong", "device": "phone"}
    answers = [client.post("/api/v1/auth/app/login", json=body).status_code for _ in range(6)]
    assert answers[-1] == 429


def test_the_owner_sees_their_phones_and_can_end_one(
    client: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    lost, kept = (app_sign_in(client, account[1], name) for name in ("Lost", "Kept"))
    signed = client.post("/api/v1/auth/login", json={"email": account[1], "password": PASSWORD})
    csrf = {"x-csrf-token": signed.json()["csrf_token"]}
    devices = client.get("/api/v1/auth/devices").json()
    # The browser itself is not among them.
    assert [(one["device"], one["this_one"]) for one in devices] == [
        ("Lost", False),
        ("Kept", False),
    ]
    path = f"/api/v1/auth/devices/{devices[0]['id']}"
    assert client.delete(path, headers=csrf).status_code == 204
    assert client.delete(path, headers=csrf).status_code == 404
    client.cookies.clear()
    for token, status in ((lost, 401), (kept, 200)):
        headers = {"authorization": f"Bearer {token}"}
        assert client.get("/api/v1/auth/me", headers=headers).status_code == status
    mine = client.get("/api/v1/auth/devices", headers={"authorization": f"Bearer {kept}"}).json()
    assert [(one["device"], one["this_one"]) for one in mine] == [("Kept", True)]


def test_one_owner_never_sees_or_ends_anothers_phone(
    phone: TestClient, other_user_id: uuid.UUID
) -> None:
    from atlas.api.security import hash_token
    from atlas.db.models import Session as SessionRow
    from atlas.db.session import user_session

    with user_session(other_user_id) as session:
        row = SessionRow(
            user_id=other_user_id,
            token_hash=hash_token(uuid.uuid4().hex),
            csrf_token="x",
            expires_at="2999-01-01T00:00:00Z",
            device="Not theirs",
        )
        session.add(row)
        session.flush()
        other = row.id
    assert [one["device"] for one in phone.get("/api/v1/auth/devices").json()] == [
        "An invented phone"
    ]
    assert phone.delete(f"/api/v1/auth/devices/{other}").status_code == 404


def test_only_the_app_may_call_from_another_address(client: TestClient) -> None:
    asks = {
        "access-control-request-method": "PUT",
        "access-control-request-headers": "authorization",
    }
    for origin in (APP, "https://localhost"):
        answer = client.options("/api/v1/settings", headers={"origin": origin, **asks})
        assert answer.status_code == 200
        assert answer.headers["access-control-allow-origin"] == origin
        assert "access-control-allow-credentials" not in answer.headers
    for origin in ("https://example.com", "http://localhost:5173", "null"):
        answer = client.options("/api/v1/settings", headers={"origin": origin, **asks})
        assert "access-control-allow-origin" not in answer.headers


def test_the_app_sends_and_reads_a_file_through_the_api(
    phone: TestClient, providers: Providers
) -> None:
    made = phone.post(
        "/api/v1/sources",
        json={
            "kind": "voice_note",
            "title": "An invented note",
            "occurred_at": "2026-01-12T10:00:00Z",
            "filename": "note.m4a",
            "content_type": "audio/mp4",
        },
    )
    assert made.status_code == 201, made.json()
    upload = made.json()["upload"]
    assert upload["url"].startswith("/api/v1/files/")
    # The link is enough by itself, as a storage link is.
    del phone.headers["authorization"]
    wrong = phone.put(upload["url"], content=b"0123456789", headers={"content-type": "text/html"})
    assert wrong.status_code == 415
    sent = phone.put(upload["url"], content=b"0123456789", headers=upload["headers"])
    assert sent.status_code == 204
    # It cannot be used to read.
    assert phone.get(upload["url"]).status_code == 404

    key = next(key for key, (data, _) in providers.blobs.objects.items() if data == b"0123456789")  # type: ignore[attr-defined]
    link = make_link(FileLink(key, "get"), 60)
    whole = phone.get(link)
    assert (whole.status_code, whole.content) == (200, b"0123456789")
    assert whole.headers["content-type"] == "audio/mp4"
    assert whole.headers["content-disposition"] == "attachment"
    assert whole.headers["cache-control"] == "no-store"
    for asked, content, span in (
        ("bytes=2-4", b"234", "2-4"),
        ("bytes=7-", b"789", "7-9"),
        ("bytes=-3", b"789", "7-9"),
        ("bytes=0-99", b"0123456789", "0-9"),
    ):
        part = phone.get(link, headers={"range": asked})
        assert (part.status_code, part.content) == (206, content)
        assert part.headers["content-range"] == f"bytes {span}/10"
    for asked in ("bytes=10-", "bytes=-0", "bytes=5-2"):
        assert phone.get(link, headers={"range": asked}).status_code == 416
    # One that makes no sense is passed over, and the whole file comes.
    assert phone.get(link, headers={"range": f"bytes={'9' * 5000}-"}).status_code == 200
    # And it cannot be used to write over the file.
    assert phone.put(link, content=b"x").status_code == 404


def test_a_browser_is_still_sent_straight_to_storage(signed_in: TestClient) -> None:
    made = signed_in.post(
        "/api/v1/sources",
        json={
            "kind": "voice_note",
            "title": "An invented note",
            "occurred_at": "2026-01-12T10:00:00Z",
            "filename": "note.m4a",
            "content_type": "audio/mp4",
        },
    )
    assert made.json()["upload"]["url"].startswith("memory://")


def test_a_link_that_was_changed_or_is_over_opens_nothing(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    link = make_link(FileLink("a/key", "get"), 60)
    token = link.rsplit("/", 1)[1]
    assert read_link(token) == FileLink("a/key", "get")
    body, signature = token.split(".")
    other = make_link(FileLink("another/key", "get"), 60).rsplit("/", 1)[1].split(".")[0]
    for bad in (
        f"{other}.{signature}",
        f"{body}.",
        body,
        "",
        ".",
        "é.é",
        f"{body}.{signature[:-4]}",
    ):
        assert read_link(bad) is None
    assert client.get(f"/api/v1/files/{other}.{signature}").status_code == 404
    now = time.time()
    monkeypatch.setattr("atlas.api.file_links.time.time", lambda: now + 61)
    assert read_link(token) is None


def test_a_file_that_is_too_large_is_stopped_on_the_way(
    client: TestClient, providers: Providers, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "file_max_bytes", 8)
    link = make_link(FileLink("a/key", "put", "audio/mp4"), 60)
    refused = client.put(link, content=b"0123456789", headers={"content-type": "audio/mp4"})
    assert refused.status_code == 413
    assert providers.blobs.head("a/key") is None


def test_a_network_is_not_given_the_password_from_the_instructions(
    account: tuple[uuid.UUID, str], owner_engine: Engine
) -> None:
    email = account[1]
    assert _has_password(email, PASSWORD)
    assert not _has_password(email, DEV_PASSWORD)
    assert not _has_password("nobody@example.com", DEV_PASSWORD)
    with owner_engine.begin() as connection:
        connection.execute(
            text("UPDATE users SET password_hash = :locked WHERE email = :email"),
            {"locked": LOCKED_PASSWORD_HASH, "email": email},
        )
    assert not _has_password(email, DEV_PASSWORD)


def test_a_new_password_signs_out_every_phone(
    phone: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    assert phone.get("/api/v1/auth/me").status_code == 200
    assert _set_password(account[1], "another invented password") == 1
    assert phone.get("/api/v1/auth/me").status_code == 401
