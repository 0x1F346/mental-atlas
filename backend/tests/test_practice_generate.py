"""A practice written from the atlas (M24-T3) and the milestone's exit: a generated
practice is run and its note reaches the atlas. Invented data; the fake model only."""

import datetime
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from atlas.db.models import Node, Practice, Run, Statement
from atlas.db.session import user_session
from atlas.graph.store import load_graph
from atlas.practices import generate
from atlas.providers.base import Providers, ToolCall
from atlas.providers.fakes import FakeExtractionModel
from tests.conftest import run_pipeline
from tests.support import Builder

API = "/api/v1"
UTC = datetime.UTC
NOTE = "My shoulders came down. I felt calmer afterwards, and a bit tired."
SHOWN = [
    generate.Shown("N1", uuid.uuid4(), "sensation", "tight chest"),
    generate.Shown("N2", uuid.uuid4(), "feeling", "dread"),
]
GOOD: dict[str, Any] = {
    "title": "Beside the tight chest",
    "kind": "breathwork",
    "minutes": 5,
    "steps": [
        "Sit somewhere you can stay for a few minutes.",
        "Breathe in gently through your nose.",
        "Breathe out a little more slowly than you breathed in.",
        "Notice the tightness in your chest without changing it.",
        "You can stop at any point.",
    ],
    "cites": ["N1"],
}


def _model(providers: Providers) -> FakeExtractionModel:
    assert isinstance(providers.extraction, FakeExtractionModel)
    return providers.extraction


def _atlas(user_id: uuid.UUID, *, days_ago: int = 1) -> dict[str, uuid.UUID]:
    """One invented session that names a sensation and a feeling."""
    when = datetime.datetime.now(UTC) - datetime.timedelta(days=days_ago)
    with user_session(user_id) as session:
        built = Builder(session, user_id).source("An invented session", when)
        ids = {}
        for kind, name in (("sensation", "tight chest"), ("feeling", "dread"), ("person", "Ada")):
            node = built.node(kind, name)
            node.last_seen_at = when
            ids[name] = node.id
        session.flush()
        return ids


def _generate(client: TestClient, providers: Providers) -> list[dict[str, Any]]:
    asked = client.post(f"{API}/practices/generate")
    assert asked.status_code == 202, asked.json()["error"]["code"]
    assert client.get(f"{API}/practices").json()["generating"] is True
    run_pipeline(providers)
    listed = client.get(f"{API}/practices").json()
    assert listed["generating"] is False
    drafts: list[dict[str, Any]] = [
        row for row in listed["practices"] if row["origin"] == "generated"
    ]
    return drafts


def _calls(providers: Providers) -> list[ToolCall]:
    return [call for call in _model(providers).calls if call.purpose == generate.PURPOSE]


# --- What is kept of a model's answer ---


def test_a_plain_script_that_cites_what_was_shown_is_kept() -> None:
    written = generate.check(GOOD, SHOWN)
    assert written.refused == [] and written.script is not None
    assert written.script.cited == (SHOWN[0].id,)
    assert written.script.kind == "breathwork" and written.script.minutes == 5
    assert len(written.script.steps) == 5


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"cites": []}, generate.NO_CITATION),
        ({"cites": ["N9"]}, generate.UNKNOWN_CITATION),
        ({"steps": ["Sit.", "Stop."]}, generate.NO_STEPS),
        ({"steps": []}, generate.NO_STEPS),
        ({"steps": ["Breathe."] * 13}, generate.TOO_MANY_STEPS),
        ({"steps": [*GOOD["steps"][:4], "x" * 501]}, generate.STEP_TOO_LONG),
        ({"title": "  "}, generate.NO_TITLE),
        ({"title": "For [N1]"}, generate.HANDLE_IN_TEXT),
        ({"steps": [*GOOD["steps"], "This will calm you down."]}, generate.CLAIM),
        ({"steps": [*GOOD["steps"], "This heals what hurts."]}, generate.CLAIM),
        ({"title": "A practice that treats dread"}, generate.CLAIM),
        ({"steps": [*GOOD["steps"], "Now hold your breath for ten."]}, generate.UNSAFE_BREATHING),
        (
            {"steps": [*GOOD["steps"], "Breathe as fast as you can for a minute."]},
            generate.UNSAFE_BREATHING,
        ),
        (
            {"steps": [*GOOD["steps"], "Keep going until you feel dizzy."]},
            generate.UNSAFE_BREATHING,
        ),
        ({"steps": [*GOOD["steps"], "Have a glass of wine first."]}, generate.SUBSTANCE),
        ({"steps": [*GOOD["steps"], "Take your medication before you start."]}, generate.SUBSTANCE),
        ({"steps": [*GOOD["steps"], "This is for your anxiety disorder."]}, generate.CLINICAL),
        ({"steps": [*GOOD["steps"], "Let the trauma leave your body."]}, generate.CLINICAL),
        ({"title": "For the depression"}, generate.CLINICAL),
        ({"steps": [*GOOD["steps"], "You have social anxiety disorder."]}, "diagnostic_language"),
    ],
)
def test_a_script_that_breaks_a_rule_is_not_kept(change: dict[str, Any], code: str) -> None:
    written = generate.check({**GOOD, **change}, SHOWN)
    assert written.script is None
    assert code in written.refused


@pytest.mark.parametrize("answer", [None, "words", {}, {"steps": "Sit."}, {"steps": [None, 3]}])
def test_an_answer_of_the_wrong_shape_is_not_kept(answer: object) -> None:
    assert generate.check(answer, SHOWN).script is None


def test_a_kind_or_length_out_of_range_is_brought_in_range() -> None:
    script = generate.check({**GOOD, "kind": "yoga", "minutes": 400}, SHOWN).script
    assert script is not None and script.kind == "other" and script.minutes == generate.MAX_MINUTES


# --- What the model is shown ---


def test_the_model_is_shown_names_of_recent_live_items_and_no_person(
    account: tuple[uuid.UUID, str],
) -> None:
    ids = _atlas(account[0])
    now = datetime.datetime.now(UTC)
    with user_session(account[0]) as session:
        shown = generate.shown_items(load_graph(session), now)
        assert {s.name for s in shown} == {"tight chest", "dread"}
        described = generate.describe(shown)
        assert "Ada" not in described and "[N1]" in described
        # A deleted item is never shown (rule 19).
        node = session.get(Node, ids["dread"])
        assert node is not None
        node.deleted_at = func.now()
        session.flush()
        assert {s.name for s in generate.shown_items(load_graph(session), now)} == {"tight chest"}


def test_with_nothing_this_week_the_last_month_is_looked_at_and_no_further(
    account: tuple[uuid.UUID, str],
) -> None:
    _atlas(account[0], days_ago=20)
    now = datetime.datetime.now(UTC)
    with user_session(account[0]) as session:
        graph = load_graph(session)
        assert len(generate.shown_items(graph, now)) == 2
        assert generate.shown_items(graph, now + datetime.timedelta(days=20)) == []


# --- The job, the draft and its review ---


def test_a_generated_practice_is_a_draft_until_the_owner_keeps_it(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    ids = _atlas(account[0])
    (draft,) = _generate(signed_in, providers)
    assert draft["status"] == "draft" and draft["origin"] == "generated"
    assert draft["script"].count("\n\n") == 4 and draft["minutes"] == 4
    assert draft["written_around"] == ["tight chest"] or draft["written_around"] == ["dread"]
    assert signed_in.get(f"{API}/practices").json()["last_generation"] == "written"
    (call,) = _calls(providers)
    # The model was given names and types, and nothing anyone said.
    sent = " ".join(block.text for block in call.user)
    assert "tight chest" in sent and "An invented session" not in sent

    # It cannot be used before it has been read and kept.
    early = signed_in.post(f"{API}/practice-sessions", json={"practice_id": draft["id"]})
    assert early.status_code == 409
    assert early.json()["error"]["code"] == "practice_not_reviewed"

    # The owner may reword it, then keeps it.
    reworded = signed_in.patch(
        f"{API}/practices/{draft['id']}", json={"script": "Sit.\n\nBreathe.\n\nStop when you like."}
    )
    assert reworded.status_code == 200 and reworded.json()["status"] == "draft"
    kept = signed_in.patch(f"{API}/practices/{draft['id']}", json={"reviewed": True})
    assert kept.status_code == 200 and kept.json()["status"] == "ready"
    started = signed_in.post(f"{API}/practice-sessions", json={"practice_id": draft["id"]})
    assert started.status_code == 201

    with user_session(account[0]) as session:
        row = session.get(Practice, uuid.UUID(draft["id"]))
        assert row is not None and row.reviewed_at is not None and row.run_id is not None
        run = session.get(Run, row.run_id)
        assert run is not None and run.kind == generate.RUN_KIND and run.status == "succeeded"
        assert run.prompt_version == "practice_script_v1"
        # Once what it was written around is deleted, it is no longer named.
        for node_id in ids.values():
            node = session.get(Node, node_id)
            assert node is not None
            node.deleted_at = func.now()
    listed = signed_in.get(f"{API}/practices").json()["practices"]
    assert next(row for row in listed if row["id"] == draft["id"])["written_around"] == []


def test_with_an_empty_atlas_no_model_is_asked_and_nothing_is_written(
    signed_in: TestClient, providers: Providers
) -> None:
    assert _generate(signed_in, providers) == []
    assert _calls(providers) == []
    assert signed_in.get(f"{API}/practices").json()["last_generation"] == "nothing"


def test_a_script_the_checks_refuse_is_never_stored(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    _atlas(account[0])
    _model(providers).handlers[generate.PURPOSE] = lambda request: {
        **GOOD,
        "steps": [*GOOD["steps"], "Hold your breath until you feel dizzy. This will cure it."],
    }
    assert _generate(signed_in, providers) == []
    assert signed_in.get(f"{API}/practices").json()["last_generation"] == "refused"
    with user_session(account[0]) as session:
        run = session.scalars(select(Run).where(Run.kind == generate.RUN_KIND)).one()
        # The run keeps why, as codes, and none of the words.
        assert run.raw_output is not None
        assert set(run.raw_output["refused"]) == {generate.CLAIM, generate.UNSAFE_BREATHING}
        assert "dizzy" not in str(run.raw_output)


def test_drafts_must_be_read_before_more_are_asked_for(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    _atlas(account[0])
    for expected in range(1, generate.MAX_DRAFTS + 1):
        assert len(_generate(signed_in, providers)) == expected
    full = signed_in.post(f"{API}/practices/generate")
    assert full.status_code == 409 and full.json()["error"]["code"] == "too_many_drafts"
    # A draft the owner does not want is removed, and there is room again.
    drafts = [
        row
        for row in signed_in.get(f"{API}/practices").json()["practices"]
        if row["status"] == "draft"
    ]
    assert signed_in.delete(f"{API}/practices/{drafts[0]['id']}").status_code == 204
    assert signed_in.post(f"{API}/practices/generate").status_code == 202
    # Asking twice while one is on its way queues one.
    assert signed_in.post(f"{API}/practices/generate").status_code == 202
    run_pipeline(providers)
    assert len(_calls(providers)) == generate.MAX_DRAFTS + 1


def test_a_generated_practice_is_run_and_its_note_reaches_the_atlas(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    """The milestone's exit."""
    _atlas(account[0])
    (draft,) = _generate(signed_in, providers)
    signed_in.patch(f"{API}/practices/{draft['id']}", json={"reviewed": True})
    before = signed_in.post(f"{API}/check-ins", json={"mood": 2, "energy": 2}).json()["id"]
    started = signed_in.post(
        f"{API}/practice-sessions", json={"practice_id": draft["id"], "before_check_in_id": before}
    ).json()
    after = signed_in.post(f"{API}/check-ins", json={"mood": 3, "energy": 2}).json()["id"]
    ended = signed_in.patch(
        f"{API}/practice-sessions/{started['id']}",
        json={"end": True, "after_check_in_id": after, "note": NOTE},
    ).json()
    source_id = ended["note_source_id"]
    assert ended["ended_at"] and source_id
    with user_session(account[0]) as session:
        held = session.scalar(select(func.count()).select_from(Statement)) or 0
    run_pipeline(providers)

    source = signed_in.get(f"{API}/sources/{source_id}").json()
    assert source["kind"] == "note" and source["status"] == "ready"
    transcript = signed_in.get(f"{API}/sources/{source_id}/transcript").json()
    assert [speaker["role"] for speaker in transcript["speakers"]] == ["self"]
    with user_session(account[0]) as session:
        said = session.scalars(
            select(Statement).where(Statement.source_id == uuid.UUID(source_id))
        ).all()
        assert said and len(said) + held == session.scalar(
            select(func.count()).select_from(Statement)
        )
        # The script itself is not a source and is evidence of nothing (rule 13).
        assert all(statement.speaker_role == "self" for statement in said)
