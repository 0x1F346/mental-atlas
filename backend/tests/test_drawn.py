"""What was drawn from a source, on its transcript (M20-T2). Invented data only."""

import datetime
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.models import Edge, Evidence, Node, Segment, Statement
from atlas.db.session import user_session
from tests.support import Builder, build_first_session
from tests.test_live_rows import soft_delete

API = "/api/v1"
WHEN = datetime.datetime(2026, 4, 2, 9, tzinfo=datetime.UTC)


def _first_session(user_id: uuid.UUID) -> uuid.UUID:
    with user_session(user_id) as session:
        return build_first_session(Builder(session, user_id)).source.id


def _drawn(client: TestClient, source_id: uuid.UUID) -> dict:  # type: ignore[type-arg]
    response = client.get(f"{API}/sources/{source_id}/drawn")
    assert response.status_code == 200
    body: dict = response.json()  # type: ignore[type-arg]
    return body


def _names(segment: dict) -> list[str]:  # type: ignore[type-arg]
    return sorted(chip["name"] for chip in segment["concepts"])


def test_it_needs_sign_in_and_an_existing_source(client: TestClient, signed_in: TestClient) -> None:
    assert signed_in.get(f"{API}/sources/{uuid.uuid4()}/drawn").status_code == 404
    signed_in.cookies.clear()
    assert client.get(f"{API}/sources/{uuid.uuid4()}/drawn").status_code == 401


def test_counts_and_each_line_with_its_spans_and_concepts(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    source_id = _first_session(account[0])

    drawn = _drawn(signed_in, source_id)

    assert (drawn["statements"], drawn["concepts"], drawn["relationships"]) == (3, 5, 3)
    with user_session(account[0]) as session:
        segments = session.scalars(
            select(Segment).where(Segment.source_id == source_id).order_by(Segment.idx)
        ).all()
        lengths = {str(segment.id): len(segment.text) for segment in segments}
        order = [str(segment.id) for segment in segments]
    assert [line["segment_id"] for line in drawn["segments"]] == order
    for line in drawn["segments"]:
        assert [(q["start"], q["end"]) for q in line["quotes"]] == [
            (0, lengths[line["segment_id"]])
        ]
    first, second, third = drawn["segments"]
    assert _names(first) == ["Dana", "Review with Dana, January 2026", "dread"]
    assert _names(second) == ["I will be found out"]
    assert _names(third) == ["I will be found out", "going quiet"]
    chip = second["concepts"][0]
    assert (chip["type"], chip["status_line"] != "") == ("belief", True)


def test_a_span_is_counted_from_the_start_of_its_line(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    user_id = account[0]
    with user_session(user_id) as session:
        built = Builder(session, user_id).source("Invented long session", WHEN)
        statement = built.say("self", "Invented line. I slept badly all week.")
        segment = session.get(Segment, statement.segment_id)
        assert segment is not None
        # The line starts 400 characters into the source's text; the quote is its second sentence.
        segment.start_char, segment.end_char = 400, 400 + len(segment.text)
        statement.quote = "I slept badly all week."
        statement.quote_start_char, statement.quote_end_char = 415, 438
        session.flush()
        source_id = built.source.id

    (line,) = _drawn(signed_in, source_id)["segments"]

    assert [(q["start"], q["end"]) for q in line["quotes"]] == [(15, 38)]
    assert line["concepts"] == []


def test_the_owners_own_point_is_not_a_chip(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    user_id = account[0]
    with user_session(user_id) as session:
        built = Builder(session, user_id).source("Invented session", WHEN)
        said = built.say("self", "I have been tired.")
        me = session.scalars(select(Node).where(Node.is_system)).one()
        assert me.attributes["is_self"]
        built.link(said, me)
        built.link(said, built.node("feeling", "tiredness"))
        built.commit()
        source_id = built.source.id

    drawn = _drawn(signed_in, source_id)

    assert drawn["concepts"] == 1
    assert _names(drawn["segments"][0]) == ["tiredness"]


def test_nothing_deleted_is_counted_or_shown(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    user_id = account[0]
    source_id = _first_session(user_id)
    with user_session(user_id) as session:
        quiet = session.scalars(select(Node).where(Node.name == "going quiet")).one()
        led_to = session.scalars(select(Edge).where(Edge.type == "LED_TO")).one()
        observed = session.scalars(
            select(Statement).where(Statement.speaker_role == "therapist")
        ).one()
        soft_delete(session, Node, {quiet.id})
        soft_delete(session, Edge, {led_to.id})
        soft_delete(session, Statement, {observed.id})
        soft_delete(
            session,
            Evidence,
            set(session.scalars(select(Evidence.id).where(Evidence.statement_id == observed.id))),
        )

    drawn = _drawn(signed_in, source_id)

    # The therapist's line is gone with its statement; the belief stays through the owner's line.
    assert (drawn["statements"], drawn["concepts"], drawn["relationships"]) == (2, 4, 2)
    assert len(drawn["segments"]) == 2
    assert _names(drawn["segments"][1]) == ["I will be found out"]


def test_another_user_sees_no_such_source(signed_in: TestClient, other_user_id: uuid.UUID) -> None:
    source_id = _first_session(other_user_id)

    assert signed_in.get(f"{API}/sources/{source_id}/drawn").status_code == 404
