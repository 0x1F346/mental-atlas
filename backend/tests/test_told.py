"""A dose mentioned to Ljós is offered for one tap, and written by nothing else
(M21-T3). Invented data only."""

import datetime
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from atlas.db.models import IntakeEvent, Regimen, Substance
from atlas.db.session import user_session
from atlas.medication import told

API = "/api/v1"
TODAY = datetime.datetime.now(datetime.UTC).date()


def _regimen(
    user_id: uuid.UUID,
    name: str,
    *,
    dose: str = "one tablet",
    schedule: dict[str, object] | None = None,
    ended_on: datetime.date | None = None,
) -> uuid.UUID:
    with user_session(user_id) as session:
        substance = Substance(user_id=user_id, name=name)
        session.add(substance)
        session.flush()
        regimen = Regimen(
            user_id=user_id,
            substance_id=substance.id,
            dose_text=dose,
            schedule=schedule or {"kind": "daily", "times": ["08:00"]},
            started_on=TODAY - datetime.timedelta(days=30),
            ended_on=ended_on,
        )
        session.add(regimen)
        session.flush()
        return regimen.id


def _offers(user_id: uuid.UUID, text: str) -> list[told.Offer]:
    with user_session(user_id) as session:
        return told.offers(session, text)


@pytest.mark.parametrize(
    ("text", "outcome"),
    [
        ("I took my Inventol this morning.", "taken"),
        ("Just had the inventol, and now I feel a bit flat.", "taken"),
        ("I've taken Inventol already", "taken"),
        ("I skipped the Inventol today.", "skipped"),
        ("I forgot to take my inventol again.", "skipped"),
        ("I didn't take the Inventol last night.", "skipped"),
        ("I haven\u2019t taken Inventol yet today.", "skipped"),
    ],
)
def test_a_report_of_a_dose_is_offered(user_id: uuid.UUID, text: str, outcome: str) -> None:
    regimen_id = _regimen(user_id, "Inventol")
    (offer,) = _offers(user_id, text)
    assert (offer.regimen_id, offer.substance_name, offer.outcome) == (
        regimen_id,
        "Inventol",
        outcome,
    )
    assert offer.dose_text == "one tablet"


@pytest.mark.parametrize(
    "text",
    [
        "Should I take Inventol with food?",
        "I took Inventol, is that okay?",
        "I will take my Inventol after dinner.",
        "I am going to take the Inventol later.",
        "If I took Inventol twice, what would happen.",
        "I almost took my Inventol twice.",
        "I need to take my Inventol.",
        "Inventol makes me sleepy.",
        "I took a long walk and thought about it.",
        "I took Otherol once, years ago.",
        "I have never taken Inventol in the evening.",
    ],
)
def test_a_question_a_plan_or_another_subject_is_not_offered(user_id: uuid.UUID, text: str) -> None:
    _regimen(user_id, "Inventol")
    assert _offers(user_id, text) == []


def test_my_meds_means_everything_scheduled_and_never_what_is_as_needed(
    user_id: uuid.UUID,
) -> None:
    first = _regimen(user_id, "Aldomir")
    second = _regimen(user_id, "Zincal")
    _regimen(user_id, "Calmex", schedule={"kind": "as_needed"})
    found = _offers(user_id, "Took my morning meds, then went out.")
    assert [(offer.regimen_id, offer.outcome) for offer in found] == [
        (first, "taken"),
        (second, "taken"),
    ]
    # A name wins over the general word, and each sentence is read on its own.
    mixed = _offers(user_id, "I took Calmex. I skipped Zincal.")
    assert {(offer.substance_name, offer.outcome) for offer in mixed} == {
        ("Calmex", "taken"),
        ("Zincal", "skipped"),
    }


def test_a_regimen_that_has_ended_is_not_offered_and_a_name_must_be_whole(
    user_id: uuid.UUID,
) -> None:
    _regimen(user_id, "Inventol", ended_on=TODAY - datetime.timedelta(days=10))
    _regimen(user_id, "Zinc")
    assert _offers(user_id, "I took my Inventol.") == []
    assert _offers(user_id, "I took Zincal today.") == []
    assert len(_offers(user_id, "I took zinc today.")) == 1


def test_at_most_four_are_offered_and_none_without_a_list(user_id: uuid.UUID) -> None:
    assert _offers(user_id, "I took my meds.") == []
    for index in range(6):
        _regimen(user_id, f"Inventol {index}")
    assert len(_offers(user_id, "I took my meds.")) == told.MAX_OFFERS


# --- For the page ---------------------------------------------------------------


def test_the_page_asks_what_a_message_reports_and_nothing_is_written_until_the_tap(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    user_id = account[0]
    regimen_id = _regimen(user_id, "Inventol", dose="½ tablet")
    read = signed_in.post(
        f"{API}/intake/told", json={"text": "I took my Inventol and then sat in the garden."}
    )
    assert read.status_code == 200
    assert read.json()["offers"] == [
        {
            "regimen_id": str(regimen_id),
            "substance_name": "Inventol",
            "dose_text": "½ tablet",
            "outcome": "taken",
        }
    ]
    with user_session(user_id) as session:
        assert session.scalar(select(func.count()).select_from(IntakeEvent)) == 0

    # The tap is an ordinary call by the owner. With no scheduled time named, it is
    # listed for the day beside the regimen's own times.
    tapped = signed_in.post(
        f"{API}/intake", json={"regimen_id": str(regimen_id), "outcome": "taken"}
    )
    assert tapped.status_code == 201
    day = signed_in.get(f"{API}/intake/today").json()
    assert [entry["regimen_id"] for entry in day["as_needed"]] == [str(regimen_id)]
    assert len(day["as_needed"][0]["intakes"]) == 1
    assert day["slots"][0]["intake"] is None


def test_an_ordinary_message_gets_no_offer(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    _regimen(account[0], "Inventol")
    read = signed_in.post(f"{API}/intake/told", json={"text": "I sat in the garden for a while."})
    assert read.json() == {"offers": []}


def test_a_conversation_turn_itself_says_nothing_of_a_dose(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: object
) -> None:
    """The companion's path does not read the list: the reply stream carries no offer."""
    _regimen(account[0], "Inventol")
    conversation = signed_in.post(f"{API}/conversations", json={}).json()
    answered = signed_in.post(
        f"{API}/conversations/{conversation['id']}/turns",
        json={"text": "I took my Inventol this morning."},
    )
    assert answered.status_code == 200
    assert "regimen_id" not in answered.text and "dose" not in answered.text
    with user_session(account[0]) as session:
        assert session.scalar(select(func.count()).select_from(IntakeEvent)) == 0
