"""Which short explanations the owner has put away (D-153)."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.models import UserSettings
from atlas.db.session import user_session

API = "/api/v1"


def test_a_hint_put_away_stays_away_until_all_are_asked_for_again(signed_in: TestClient) -> None:
    def put(**body: object) -> list[str]:
        kept = signed_in.put(f"{API}/settings", json=body)
        assert kept.status_code == 200, kept.text
        seen: list[str] = kept.json()["hints_seen"]
        return seen

    assert signed_in.get(f"{API}/settings").json()["hints_seen"] == []
    assert put(hints_seen=["rune", "ljos", "rune"]) == ["ljos", "rune"]
    # Another setting leaves them as they are.
    assert put(music=False) == ["ljos", "rune"]
    assert put(hints_seen=[]) == []
    assert signed_in.put(f"{API}/settings", json={"hints_seen": ["streak"]}).status_code == 422


def test_they_are_the_owners_own(signed_in: TestClient, other_user_id: uuid.UUID) -> None:
    signed_in.put(f"{API}/settings", json={"hints_seen": ["review"]})
    with user_session(other_user_id) as session:
        assert session.scalars(select(UserSettings.hints_seen)).all() in ([], [[]])
