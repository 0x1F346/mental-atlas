"""The home document. Invented data only."""

import datetime
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from atlas.api.routes.home import CHECK_IN_CARD, GLOW_FLOOR
from atlas.db.models import LifeArea, Node
from atlas.db.session import user_session
from atlas.evaluation.fixtures import load_fixture
from atlas.providers.base import Providers
from tests.test_extraction import process, use_oracle

API = "/api/v1"


def test_home_needs_a_signed_in_user(client: TestClient) -> None:
    assert client.get(f"{API}/home").status_code == 401


def test_with_an_empty_atlas_ljos_listens_with_a_faint_glow(signed_in: TestClient) -> None:
    home = signed_in.get(f"{API}/home").json()
    # Someone new has not met him yet (M12-T2).
    assert home == {
        "ljos": {"state": "listening", "glow": GLOW_FLOOR, "met": False},
        # No greeting before they have met; he introduces himself (M12-T5).
        "greeting": None,
        # Nothing checked in today, so the one card offers it (M13-T2).
        "cards": [CHECK_IN_CARD.model_dump()],
    }


def test_the_check_in_card_goes_once_there_is_a_check_in_today(signed_in: TestClient) -> None:
    now = datetime.datetime.now(datetime.UTC)
    yesterday = (now - datetime.timedelta(days=1)).isoformat()
    signed_in.post(f"{API}/check-ins", json={"mood": 3, "energy": 3, "at": yesterday})
    # The browser says when its day began: yesterday's check-in is not today's.
    day = {"day_start": (now - datetime.timedelta(hours=1)).isoformat()}
    assert [card["kind"] for card in signed_in.get(f"{API}/home", params=day).json()["cards"]] == [
        "check_in"
    ]
    signed_in.post(f"{API}/check-ins", json={"mood": 3, "energy": 3})
    assert signed_in.get(f"{API}/home", params=day).json()["cards"] == []
    assert signed_in.get(f"{API}/home").json()["cards"] == []


def test_the_check_in_card_says_nothing_of_other_days() -> None:
    words = f"{CHECK_IN_CARD.title} {CHECK_IN_CARD.detail}".lower()
    assert not any(word in words for word in ("yesterday", "missed", "streak", "again", "since"))
    assert not any(char.isdigit() for char in words)


def test_the_glow_follows_the_life_areas_that_hold_a_live_concept(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    use_oracle(providers)
    process(user_id, providers, load_fixture("session_one"))
    with user_session(user_id) as session:
        areas = len(session.scalars(select(LifeArea)).all())
        homes = set(
            session.scalars(
                select(Node.life_area_id).where(
                    Node.life_area_id.is_not(None), Node.is_system.is_(False)
                )
            )
        )
    assert 0 < len(homes) < areas
    lit = signed_in.get(f"{API}/home").json()["ljos"]["glow"]
    assert lit == round(GLOW_FLOOR + (1 - GLOW_FLOOR) * len(homes) / areas, 3)

    # A deleted concept lights nothing (rule 19).
    with user_session(user_id) as session:
        session.execute(
            update(Node).where(Node.is_system.is_(False)).values(deleted_at=Node.created_at)
        )
    assert signed_in.get(f"{API}/home").json()["ljos"]["glow"] == GLOW_FLOOR
