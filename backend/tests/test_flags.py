"""Things to bring to therapy (M20-T6). Invented data only."""

import datetime
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from atlas.db.models import (
    Edge,
    Insight,
    Node,
    Run,
    Statement,
    TherapyAppointment,
    TherapyFlag,
)
from atlas.db.session import user_session
from atlas.graph.store import load_graph
from atlas.insights import body, brief, runner
from atlas.providers.base import Providers
from atlas.settings import get_settings
from atlas.therapy import flags
from tests.support import Builder, build_first_session
from tests.test_insights import _payload as summary_payload
from tests.test_live_rows import soft_delete

API = "/api/v1"
UTC = datetime.UTC


def _atlas(user_id: uuid.UUID, providers: Providers) -> dict[str, uuid.UUID]:
    """One invented session with its summary, and the ids of things in it."""
    with user_session(user_id) as session:
        built = build_first_session(Builder(session, user_id))
        runner.run(session, user_id, summary_payload(built.source.id), providers, get_settings())
        said = session.scalars(select(Statement).where(Statement.speaker_role == "self")).first()
        observed = session.scalars(
            select(Statement).where(Statement.speaker_role == "therapist")
        ).one()
        led_to = session.scalars(select(Edge).where(Edge.type == "LED_TO")).one()
        insight = session.scalars(select(Insight)).one()
        assert said is not None
        return {
            "source": built.source.id,
            "dread": built.builder.nodes["dread"].id,
            "quiet": built.builder.nodes["going quiet"].id,
            "led_to": led_to.id,
            "said": said.id,
            "observed": observed.id,
            "insight": insight.id,
        }


def _flag(client: TestClient, kind: str, target_id: uuid.UUID, **more: Any) -> dict[str, Any]:
    response = client.put(
        f"{API}/therapy/flags", json={"target_kind": kind, "target_id": str(target_id), **more}
    )
    assert response.status_code == 200, response.json()["error"]["code"]
    made: dict[str, Any] = response.json()
    return made


def _listed(client: TestClient) -> list[dict[str, Any]]:
    response = client.get(f"{API}/therapy/flags")
    assert response.status_code == 200
    listed: list[dict[str, Any]] = response.json()["flags"]
    return listed


def test_flags_need_sign_in_and_the_csrf_token(client: TestClient, signed_in: TestClient) -> None:
    put = {"target_kind": "node", "target_id": str(uuid.uuid4())}
    del signed_in.headers["x-csrf-token"]
    assert signed_in.put(f"{API}/therapy/flags", json=put).status_code == 403
    assert signed_in.delete(f"{API}/therapy/flags/{uuid.uuid4()}").status_code == 403
    signed_in.cookies.clear()
    assert client.get(f"{API}/therapy/flags").status_code == 401


def test_any_atlas_item_can_be_flagged_and_is_listed_with_what_it_is(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    ids = _atlas(account[0], providers)

    _flag(signed_in, "node", ids["dread"], note="  Ask why it is always Sundays.  ")
    _flag(signed_in, "edge", ids["led_to"])
    _flag(signed_in, "statement", ids["observed"])
    _flag(signed_in, "insight", ids["insight"], part=1)

    concept, link, quote, line = _listed(signed_in)
    assert (concept["text"], concept["note"], concept["node_id"]) == (
        "dread",
        "Ask why it is always Sundays.",
        str(ids["dread"]),
    )
    assert concept["status_line"] and concept["is_hypothesis"] is False
    assert (link["text"], link["edge_id"], link["node_id"]) == (
        "dread → going quiet",
        str(ids["led_to"]),
        str(ids["dread"]),
    )
    assert link["is_hypothesis"] is True  # It rests on an implied link only.
    assert (quote["text"], quote["speaker_role"], quote["source_id"]) == (
        "It sounds like you expect to be found out.",
        "therapist",
        str(ids["source"]),
    )
    assert quote["segment_id"]
    assert (line["part"], line["source_id"]) == (1, str(ids["source"]))
    assert "therapist" in line["text"].lower()


def test_flagging_twice_keeps_one_flag_and_a_note_can_be_changed(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    ids = _atlas(account[0], providers)

    first = _flag(signed_in, "node", ids["dread"], note="An invented why.")
    again = _flag(signed_in, "node", ids["dread"])
    noted = _flag(signed_in, "node", ids["dread"], note="Another invented why.")

    assert first["id"] == again["id"] == noted["id"]
    assert (again["note"], noted["note"]) == ("An invented why.", "Another invented why.")
    assert len(_listed(signed_in)) == 1
    changed = signed_in.patch(f"{API}/therapy/flags/{first['id']}", json={"note": ""})
    assert changed.status_code == 204 and _listed(signed_in)[0]["note"] == ""
    long = signed_in.patch(f"{API}/therapy/flags/{first['id']}", json={"note": "x" * 1001})
    assert (long.status_code, long.json()["error"]["code"]) == (422, "note_too_long")


def test_a_flag_brought_up_leaves_the_list_and_the_thing_can_be_flagged_again(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    ids = _atlas(account[0], providers)
    first = _flag(signed_in, "node", ids["dread"])

    done = signed_in.patch(f"{API}/therapy/flags/{first['id']}", json={"resolved": True})

    assert done.status_code == 204 and _listed(signed_in) == []
    again = _flag(signed_in, "node", ids["dread"])
    assert again["id"] != first["id"]
    assert signed_in.delete(f"{API}/therapy/flags/{again['id']}").status_code == 204
    assert _listed(signed_in) == []
    assert signed_in.delete(f"{API}/therapy/flags/{again['id']}").status_code == 404


def test_what_is_not_there_cannot_be_flagged(
    signed_in: TestClient,
    account: tuple[uuid.UUID, str],
    other_user_id: uuid.UUID,
    providers: Providers,
) -> None:
    ids = _atlas(account[0], providers)
    theirs = _atlas(other_user_id, providers)

    def refused(kind: str, target_id: uuid.UUID, **more: Any) -> tuple[int, str]:
        response = signed_in.put(
            f"{API}/therapy/flags",
            json={"target_kind": kind, "target_id": str(target_id), **more},
        )
        return response.status_code, response.json()["error"]["code"]

    assert refused("node", uuid.uuid4()) == (404, "target_not_found")
    assert refused("node", theirs["dread"]) == (404, "target_not_found")
    assert refused("statement", ids["dread"]) == (404, "target_not_found")
    assert refused("insight", ids["insight"], part=9) == (404, "target_not_found")
    assert refused("insight", ids["insight"]) == (422, "target_unknown")
    assert refused("node", ids["dread"], part=0) == (422, "target_unknown")
    assert (
        signed_in.put(
            f"{API}/therapy/flags", json={"target_kind": "source", "target_id": str(ids["source"])}
        ).status_code
        == 422
    )
    assert _listed(signed_in) == []


def test_a_flag_on_something_deleted_shows_nothing_and_comes_back_with_it(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    ids = _atlas(user_id, providers)
    _flag(signed_in, "node", ids["quiet"], note="An invented why.")
    _flag(signed_in, "statement", ids["observed"])
    _flag(signed_in, "insight", ids["insight"], part=1)  # Rests on the therapist's statement.
    _flag(signed_in, "node", ids["dread"])

    with user_session(user_id) as session:
        soft_delete(session, Node, {ids["quiet"]})
        soft_delete(session, Statement, {ids["observed"]})

    assert [flag["text"] for flag in _listed(signed_in)] == ["dread"]
    assert "going quiet" not in str(_listed(signed_in))
    with user_session(user_id) as session:
        # Kept, not removed: restoring the thing brings its flag back.
        assert len(session.scalars(select(TherapyFlag)).all()) == 4
        session.execute(
            update(Node).where(Node.id == ids["quiet"]).values(deleted_at=None, deleted_reason=None)
        )
    assert [flag["text"] for flag in _listed(signed_in)] == ["going quiet", "dread"]


def test_only_the_owner_sees_or_changes_a_flag(
    signed_in: TestClient, other_user_id: uuid.UUID, providers: Providers
) -> None:
    theirs = _atlas(other_user_id, providers)
    with user_session(other_user_id) as session:
        graph = load_graph(session)
        flag = flags.put(session, graph, other_user_id, kind="node", target_id=theirs["dread"])
        flag_id = flag.id

    assert _listed(signed_in) == []
    assert signed_in.patch(f"{API}/therapy/flags/{flag_id}", json={"note": "x"}).status_code == 404
    assert signed_in.delete(f"{API}/therapy/flags/{flag_id}").status_code == 404


def test_the_table_keeps_one_open_flag_per_thing_and_a_part_only_for_a_summary_line(
    db: Session, user_id: uuid.UUID
) -> None:
    target = uuid.uuid4()
    db.add(TherapyFlag(user_id=user_id, target_kind="node", target_id=target))
    db.flush()
    with pytest.raises(IntegrityError, match="uq_therapy_flags_open"), db.begin_nested():
        db.add(TherapyFlag(user_id=user_id, target_kind="node", target_id=target))
        db.flush()
    with pytest.raises(IntegrityError, match="ck_therapy_flags_part"), db.begin_nested():
        db.add(TherapyFlag(user_id=user_id, target_kind="node", target_id=uuid.uuid4(), part=0))
        db.flush()


# --- In the brief ---------------------------------------------------------------


def test_what_was_flagged_is_in_the_brief_with_the_owners_note(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    ids = _atlas(user_id, providers)
    _flag(signed_in, "node", ids["dread"], note="Ask why it is always Sundays.")
    _flag(signed_in, "edge", ids["led_to"])
    _flag(signed_in, "statement", ids["observed"])
    _flag(signed_in, "insight", ids["insight"], part=0)
    done = _flag(signed_in, "node", ids["quiet"])
    signed_in.patch(f"{API}/therapy/flags/{done['id']}", json={"resolved": True})

    with user_session(user_id) as session:
        row = TherapyAppointment(user_id=user_id, at=datetime.datetime.now(UTC))
        session.add(row)
        session.flush()
        _, paragraphs = brief.build(session, load_graph(session), row, datetime.datetime.now(UTC))
        lines = [p for p in paragraphs if p.section == brief.FLAGGED]

    concept, link, quote, line = lines
    assert concept.text == "To bring up: “dread”. My note: Ask why it is always Sundays."
    assert concept.cited == (body.Ref(body.NODE, ids["dread"]),)
    assert link.text == (
        "To bring up, a guess from what was said: how “dread” and “going quiet” go together."
    )
    assert link.label == "hypothesis"
    assert (quote.text, quote.cited) == (
        "To bring up: something that was said.",
        (body.Ref(body.STATEMENT, ids["observed"]),),
    )
    assert line.text.startswith("To bring up, from a session summary: ")
    assert all(ref.kind == body.STATEMENT for ref in line.cited)


def test_a_flag_on_something_deleted_is_not_in_the_brief(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    ids = _atlas(user_id, providers)
    _flag(signed_in, "node", ids["quiet"], note="An invented why.")
    with user_session(user_id) as session:
        soft_delete(session, Node, {ids["quiet"]})
        row = TherapyAppointment(user_id=user_id, at=datetime.datetime.now(UTC))
        session.add(row)
        session.flush()
        _, paragraphs = brief.build(session, load_graph(session), row, datetime.datetime.now(UTC))

    assert [p for p in paragraphs if p.section == brief.FLAGGED] == []


def test_a_pattern_tension_or_blind_spot_can_be_flagged_and_keeps_its_label(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    ids = _atlas(user_id, providers)
    with user_session(user_id) as session:
        run = Run(user_id=user_id, kind="analysis.blind_spots", pipeline_version=1)
        session.add(run)
        session.flush()
        spot = Node(
            user_id=user_id,
            type="blind_spot",
            name="an invented blind spot",
            normalized_name="an invented blind spot",
            status="hypothesis",
            noticed_by=["ai"],
            schema_version=1,
            run_id=run.id,
        )
        session.add(spot)
        session.flush()
        session.add(
            Edge(
                user_id=user_id,
                type="CONCERNS",
                from_node_id=spot.id,
                to_node_id=ids["dread"],
                status="hypothesis",
                noticed_by=["ai"],
                run_id=run.id,
            )
        )
        session.flush()
        spot_id = spot.id

    made = _flag(signed_in, "derived", spot_id)

    assert (made["text"], made["is_hypothesis"]) == ("an invented blind spot", True)
    with user_session(user_id) as session:
        (line,) = brief.flagged(session, load_graph(session))
    assert line.text == "To bring up, a possible blind spot, a guess: an invented blind spot."
    assert (line.label, line.cited) == ("hypothesis", (body.Ref(body.DERIVED, spot_id),))
    # A derived item is no concept: it cannot be flagged as one.
    assert (
        signed_in.put(
            f"{API}/therapy/flags", json={"target_kind": "node", "target_id": str(spot_id)}
        ).status_code
        == 404
    )
