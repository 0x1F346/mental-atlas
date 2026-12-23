"""Whether the quiet music plays is the owner's choice, and it is kept (D-125)."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from atlas.db.models import UserSettings
from atlas.db.session import user_session

API = "/api/v1"


def test_the_music_is_on_until_the_owner_turns_it_off(signed_in: TestClient) -> None:
    assert signed_in.get(f"{API}/settings").json()["music"] is True
    off = signed_in.put(f"{API}/settings", json={"music": False})
    assert off.status_code == 200
    assert off.json()["music"] is False
    assert signed_in.get(f"{API}/settings").json()["music"] is False
    # Another setting leaves it as it is.
    other = signed_in.put(f"{API}/settings", json={"review_modes": {"journal": "always"}})
    assert other.json()["music"] is False
    assert other.json()["review_modes"]["journal"] == "always"
    # And turning it on again leaves the other settings alone.
    on = signed_in.put(f"{API}/settings", json={"music": True})
    assert on.json()["music"] is True
    assert on.json()["review_modes"]["journal"] == "always"
    assert signed_in.put(f"{API}/settings", json={"music": "loud"}).status_code == 422


def test_an_owner_with_no_settings_yet_has_music_and_can_turn_it_off(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    with user_session(account[0]) as session:
        session.execute(delete(UserSettings))
    assert signed_in.get(f"{API}/settings").json()["music"] is True
    assert signed_in.put(f"{API}/settings", json={"music": False}).json()["music"] is False
    with user_session(account[0]) as session:
        assert session.scalars(select(UserSettings.music)).all() == [False]


def test_one_owner_s_choice_is_not_another_s(
    signed_in: TestClient, other_user_id: uuid.UUID
) -> None:
    assert signed_in.put(f"{API}/settings", json={"music": False}).status_code == 200
    with user_session(other_user_id) as session:
        assert session.scalar(select(UserSettings.music)) is True
