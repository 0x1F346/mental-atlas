"""Experiments (M26; plan v2 section 9.9). Invented data only."""

import datetime
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from atlas.companion import experiments as asked
from atlas.companion.session import companion_session
from atlas.db.models import CheckIn, Experiment, Node, SignalPoint, SignalSeries, Source
from atlas.db.session import user_session
from atlas.experiments import library
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.support import Builder

API = "/api/v1"
UTC = datetime.UTC
TODAY = datetime.datetime.now(UTC).date()
FOUR_WEEKS = datetime.timedelta(days=27)


def body(**more: Any) -> dict[str, Any]:
    return {
        "title": "No screens after nine",
        "question": "Do I sleep longer when the phone stays in the kitchen?",
        "starts_on": TODAY.isoformat(),
        "ends_on": (TODAY + FOUR_WEEKS).isoformat(),
        **more,
    }


def make(client: TestClient, **more: Any) -> dict[str, Any]:
    made = client.post(f"{API}/experiments", json=body(**more))
    assert made.status_code == 201, made.json()["error"]["code"]
    return dict(made.json())


def patch(client: TestClient, experiment_id: str, **sent: Any) -> Any:
    return client.patch(f"{API}/experiments/{experiment_id}", json=sent)


def code(answer: Any) -> tuple[int, str]:
    return answer.status_code, answer.json()["error"]["code"]


def _atlas(user_id: uuid.UUID) -> dict[str, uuid.UUID]:
    with user_session(user_id) as session:
        built = Builder(session, user_id).source("An invented session", datetime.datetime.now(UTC))
        ids = {
            "phone": built.node("behaviour", "checking the phone").id,
            "dread": built.node("feeling", "dread").id,
        }
        session.flush()
        return ids


def _past(user_id: uuid.UUID, experiment_id: str, ended_days_ago: int = 1) -> None:
    """Move an experiment back so that its last day has passed."""
    ends = TODAY - datetime.timedelta(days=ended_days_ago)
    with user_session(user_id) as session:
        session.execute(
            update(Experiment)
            .where(Experiment.id == uuid.UUID(experiment_id))
            .values(starts_on=ends - FOUR_WEEKS, ends_on=ends)
        )


def test_experiments_need_sign_in_and_the_csrf_token(
    client: TestClient, signed_in: TestClient
) -> None:
    del signed_in.headers["x-csrf-token"]
    assert signed_in.post(f"{API}/experiments", json=body()).status_code == 403
    signed_in.cookies.clear()
    assert client.get(f"{API}/experiments").status_code == 401


def test_an_experiment_is_a_title_a_question_items_a_signal_and_dates(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    ids = _atlas(account[0])
    made = make(
        signed_in,
        title="  No   screens after nine ",
        linked_node_ids=[str(ids["phone"]), str(ids["phone"]), str(ids["dread"])],
        series_key="check_in.sleep_hours",
    )
    assert made["title"] == "No screens after nine" and made["state"] == "running"
    assert [item["name"] for item in made["linked"]] == ["checking the phone", "dread"]
    assert made["series_key"] == "check_in.sleep_hours"
    assert made["ended"] is False and made["outcome_source_id"] is None
    listed = signed_in.get(f"{API}/experiments").json()
    assert [row["id"] for row in listed["experiments"]] == [made["id"]]
    assert [choice["key"] for choice in listed["watchable"]] == list(library.CHECK_IN_MEASURES)

    assert code(signed_in.post(f"{API}/experiments", json=body(title="  "))) == (
        422,
        "title_empty",
    )
    backwards = body(ends_on=(TODAY - datetime.timedelta(days=1)).isoformat())
    assert code(signed_in.post(f"{API}/experiments", json=backwards)) == (422, "dates_backwards")
    endless = body(ends_on=(TODAY + datetime.timedelta(days=400)).isoformat())
    assert code(signed_in.post(f"{API}/experiments", json=endless)) == (422, "too_long")
    stranger = body(linked_node_ids=[str(uuid.uuid4())])
    assert code(signed_in.post(f"{API}/experiments", json=stranger)) == (422, "item_not_found")
    for key in ("steps", "check_in.note_source_id", "check_in.id"):
        unknown = signed_in.post(f"{API}/experiments", json=body(series_key=key))
        assert code(unknown) == (422, "series_not_found")


def test_what_the_owner_wrote_can_change_while_it_runs(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    ids = _atlas(account[0])
    made = make(signed_in, linked_node_ids=[str(ids["phone"])], series_key="check_in.mood")
    edited = patch(
        signed_in,
        made["id"],
        question="An invented question.",
        linked_node_ids=[str(ids["dread"])],
        series_key=None,
        ends_on=(TODAY + datetime.timedelta(days=13)).isoformat(),
    )
    assert edited.status_code == 200
    assert edited.json()["question"] == "An invented question."
    assert [item["name"] for item in edited.json()["linked"]] == ["dread"]
    assert edited.json()["series_key"] is None
    assert edited.json()["ends_on"] == (TODAY + datetime.timedelta(days=13)).isoformat()
    early = patch(signed_in, made["id"], starts_on=(TODAY + FOUR_WEEKS).isoformat())
    assert code(early) == (422, "dates_backwards")
    assert patch(signed_in, made["id"]).status_code == 422
    assert code(patch(signed_in, str(uuid.uuid4()), title="Invented")) == (
        404,
        "experiment_not_found",
    )


def test_an_item_the_owner_deleted_is_no_longer_named(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    ids = _atlas(account[0])
    made = make(signed_in, linked_node_ids=[str(ids["phone"]), str(ids["dread"])])
    with user_session(account[0]) as session:
        session.execute(
            update(Node)
            .where(Node.id == ids["phone"])
            .values(deleted_at=datetime.datetime.now(UTC), deleted_reason="other")
        )
    read = signed_in.get(f"{API}/experiments/{made['id']}").json()
    assert [item["name"] for item in read["linked"]] == ["dread"]
    again = patch(signed_in, made["id"], linked_node_ids=[str(ids["phone"])])
    assert code(again) == (422, "item_not_found")


def test_a_four_week_experiment_closes_with_a_chart_and_a_note(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    """M26's exit condition, on invented data."""
    user_id = account[0]
    made = make(signed_in, series_key="check_in.sleep_hours")
    _past(user_id, made["id"])
    first = TODAY - datetime.timedelta(days=1) - FOUR_WEEKS
    with user_session(user_id) as session:
        for day in range(-3, 31):
            at = datetime.datetime.combine(
                first + datetime.timedelta(days=day), datetime.time(8), UTC
            )
            session.add(
                CheckIn(user_id=user_id, at=at, mood=3, energy=3, sleep_hours=6 + (day % 3) / 2)
            )
        # A check-in that says nothing of sleep is no value.
        session.add(
            CheckIn(
                user_id=user_id,
                at=datetime.datetime.combine(first, datetime.time(20), UTC),
                mood=4,
                energy=2,
            )
        )
    read = signed_in.get(f"{API}/experiments/{made['id']}").json()
    assert read["ended"] is True and read["state"] == "running"

    chart = signed_in.get(f"{API}/experiments/{made['id']}/watched").json()
    assert chart["name"] == "Sleep, from check-ins" and chart["unit"] == "hours"
    assert chart["found"] is True
    # The twenty-eight days of the experiment and none before or after.
    assert len(chart["values"]) == 28
    assert chart["values"][0]["value"] == 6.0 and chart["values"][1]["value"] == 6.5
    days = [datetime.datetime.fromisoformat(value["at"]).date() for value in chart["values"]]
    assert days[0] == first and days[-1] == TODAY - datetime.timedelta(days=1)
    assert set(chart) == {"key", "name", "unit", "found", "since", "until", "values"}

    early = patch(signed_in, made["id"], outcome="An invented line.")
    assert code(early) == (409, "not_closed")
    closed = patch(
        signed_in,
        made["id"],
        state="closed",
        outcome="  An invented line about sleeping a little longer.  ",
    )
    assert closed.status_code == 200
    assert closed.json()["state"] == "closed" and closed.json()["ended"] is False
    assert closed.json()["closed_at"] is not None
    note = closed.json()["outcome_source_id"]
    with user_session(user_id) as session:
        source = session.get(Source, uuid.UUID(note))
        assert source is not None and source.kind == "note"
        assert source.title == library.NOTE_TITLE
    # The note goes through the pipeline like any source.
    run_pipeline(providers)
    with user_session(user_id) as session:
        source = session.get(Source, uuid.UUID(note))
        assert source is not None and source.status != "uploaded"

    # Closed is kept as it was: one note, and only the name changes.
    assert code(patch(signed_in, made["id"], outcome="Another invented line.")) == (
        409,
        "note_exists",
    )
    assert code(patch(signed_in, made["id"], question="Invented?")) == (409, "closed_fixed")
    assert patch(signed_in, made["id"], title="No screens").json()["title"] == "No screens"
    # The chart is still there afterwards.
    assert len(signed_in.get(f"{API}/experiments/{made['id']}/watched").json()["values"]) == 28
    # Removing the experiment leaves the note: it is a source of its own.
    assert signed_in.delete(f"{API}/experiments/{made['id']}").status_code == 204
    with user_session(user_id) as session:
        assert session.get(Source, uuid.UUID(note)) is not None
        assert session.scalars(select(Experiment.id)).all() == []


def test_an_experiment_closed_without_a_note_can_be_given_one_later(
    signed_in: TestClient,
) -> None:
    made = make(signed_in)
    closed = patch(signed_in, made["id"], state="closed")
    assert closed.status_code == 200 and closed.json()["outcome_source_id"] is None
    later = patch(signed_in, made["id"], outcome="An invented line, a week on.")
    assert later.status_code == 200 and later.json()["outcome_source_id"] is not None
    assert later.json()["closed_at"] == closed.json()["closed_at"]


def test_a_series_of_the_owners_is_watched_and_a_removed_one_says_so(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    user_id = account[0]
    with user_session(user_id) as session:
        series = SignalSeries(user_id=user_id, key="steps", name="Steps", unit="count")
        series.origin = "manual"
        session.add(series)
        session.flush()
        for day, value in ((-1, 9000.0), (0, 4200.0), (27, 5100.0), (28, 7000.0)):
            at = datetime.datetime.combine(
                TODAY + datetime.timedelta(days=day), datetime.time(12), UTC
            )
            session.add(SignalPoint(user_id=user_id, series_id=series.id, at=at, value=value))
    listed = signed_in.get(f"{API}/experiments").json()
    assert listed["watchable"][-1] == {"key": "steps", "name": "Steps", "unit": "count"}
    made = make(signed_in, series_key="steps")
    chart = signed_in.get(f"{API}/experiments/{made['id']}/watched").json()
    assert [value["value"] for value in chart["values"]] == [4200.0, 5100.0]
    assert (chart["name"], chart["unit"], chart["found"]) == ("Steps", "count", True)

    assert signed_in.delete(f"{API}/signals/steps").status_code == 204
    gone = signed_in.get(f"{API}/experiments/{made['id']}/watched").json()
    assert gone["found"] is False and gone["values"] == []
    nothing = make(signed_in, title="Invented, watching nothing")
    assert signed_in.get(f"{API}/experiments/{nothing['id']}/watched").json() is None


def test_one_owner_never_sees_anothers_experiments(
    signed_in: TestClient, other_user_id: uuid.UUID
) -> None:
    make(signed_in)
    with user_session(other_user_id) as session:
        assert library.listing(session) == []


def test_an_experiment_is_on_the_timeline_by_its_name(signed_in: TestClient) -> None:
    made = make(signed_in)
    found = signed_in.get(f"{API}/timeline", params={"kinds": "experiment"}).json()["entries"]
    assert [(entry["title"], entry["ref_id"], entry["date_only"]) for entry in found] == [
        ("No screens after nine", made["id"], True)
    ]
    assert found[0]["ends_at"] is not None


# --- Ljós asks how it went (M26-T3) -----------------------------------------------


def _block(providers: Providers) -> str | None:
    from tests.test_memory import replies

    for part in replies(providers)[-1].system:
        if part.text.startswith("An experiment ended."):
            return part.text
    return None


def test_ljos_is_told_an_experiment_ended_until_the_owner_has_said_how_it_went(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    from tests.test_memory import replies, say, start

    made = make(signed_in, series_key="check_in.mood")
    # Still running: he is told nothing.
    say(signed_in, start(signed_in), "An invented line about the week.")
    assert _block(providers) is None

    _past(account[0], made["id"], ended_days_ago=3)
    say(signed_in, start(signed_in), "An invented line about the week.")
    block = _block(providers)
    assert block is not None
    assert '"No screens after nine"' in block and "3 days ago" in block
    # The name and the day; not the question, the signal or a value.
    everything = "\n".join(part.text for part in replies(providers)[-1].system)
    assert "kitchen" not in everything and "check_in" not in everything
    assert asked.VERSION in _prompt_version(account[0])

    assert patch(signed_in, made["id"], state="closed", outcome="An invented line.").status_code
    say(signed_in, start(signed_in), "An invented line about the week.")
    assert _block(providers) is None


def _prompt_version(user_id: uuid.UUID) -> str:
    from atlas.db.models import ConversationTurn

    with user_session(user_id) as session:
        versions = session.scalars(
            select(ConversationTurn.prompt_version)
            .where(ConversationTurn.prompt_version.is_not(None))
            .order_by(ConversationTurn.created_at.desc(), ConversationTurn.id.desc())
        ).all()
    return versions[0] or ""


def test_an_experiment_long_over_is_not_raised(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    from tests.test_memory import say, start

    made = make(signed_in)
    _past(account[0], made["id"], ended_days_ago=15)
    say(signed_in, start(signed_in), "An invented line about the week.")
    assert _block(providers) is None


def test_how_long_ago_an_experiment_ended_is_said_in_days() -> None:
    day = datetime.date(2026, 3, 10)
    assert asked.when(day - datetime.timedelta(days=1), day) == "yesterday"
    assert asked.when(day - datetime.timedelta(days=5), day) == "5 days ago"


def test_the_companion_role_reads_an_experiments_name_and_not_its_question(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    made = make(signed_in)
    _past(account[0], made["id"])
    with companion_session(account[0]) as session:
        assert asked.over(session) is not None
        for privilege in ("INSERT", "UPDATE", "DELETE"):
            assert not session.scalar(
                text("SELECT has_table_privilege(current_user, 'experiments', :p)"),
                {"p": privilege},
            )
    for column in ("question", "linked_node_ids", "series_key", "starts_on"):
        try:
            with companion_session(account[0]) as session:
                session.execute(text(f"SELECT {column} FROM experiments"))
        except DBAPIError:
            continue
        raise AssertionError(f"the companion role read {column}")
