"""The curiosity queue (M15-T2, plan v2 section 8.5): candidates, tiers, the planner and
what Ljós is shown of it. Invented data only."""

import datetime
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, text, update

from atlas.companion import curiosity, guard
from atlas.companion.curiosity import FEELINGS, LIGHT, LITTLE_KNOWN, NOTHING_KNOWN
from atlas.companion.handles import NODE, QUESTION, Handles
from atlas.companion.reply import SAFE_LISTENING_TEXT
from atlas.companion.session import companion_session
from atlas.db.models import ConversationTurn, QuestionCandidate, Source
from atlas.db.session import user_session
from atlas.graph import coverage
from atlas.graph.store import load_graph
from atlas.providers.base import ConversationRequest, Providers
from tests.test_coverage import concept
from tests.test_item_edits import done, landmark
from tests.test_memory import answer, model_of, replies, say, seeded, shown

__all__ = ["seeded"]

API = "/api/v1"
OWNER_LINE = "An invented line about an ordinary day."


def curious(client: TestClient) -> str:
    started = client.post(f"{API}/conversations", json={"state": "curious"})
    assert started.status_code in (200, 201), started.text
    return str(started.json()["id"])


def queue(user_id: uuid.UUID, state: str | None = "open") -> list[QuestionCandidate]:
    with user_session(user_id) as session:
        rows = session.scalars(
            select(QuestionCandidate).order_by(QuestionCandidate.rank, QuestionCandidate.id)
        ).all()
        session.expunge_all()
    return [row for row in rows if state is None or row.state == state]


def keys(user_id: uuid.UUID) -> list[str]:
    return [row.topic_key for row in queue(user_id)]


def block_of(request: ConversationRequest) -> list[str]:
    """The lines of the Curiosity block of one request, without its heading."""
    for part in request.system:
        if part.text.startswith("Curiosity."):
            return part.text.splitlines()[1:]
    return []


def asking(handle: str, words: str = "What is that part of your days like?") -> dict[str, Any]:
    return answer(words, question="new_topic", asked=handle)


# --- What is proposed ------------------------------------------------------------


def test_an_empty_atlas_proposes_who_and_what_is_there_in_every_light_area() -> None:
    proposed = curiosity.propose(coverage.measure_nodes([]))
    # Nothing is known anywhere, so nothing is asked yet about how any of it feels.
    assert [p.topic.key for p in proposed] == [f"{area}.around" for area in coverage.AREAS]
    assert {p.reason for p in proposed} == {NOTHING_KNOWN}
    tiers = {p.topic.area: p.topic.tier for p in proposed}
    assert tiers.pop("body_health") == FEELINGS and set(tiers.values()) == {LIGHT}


def test_the_thinnest_area_comes_first_and_feelings_follow_what_is_there() -> None:
    proposed = curiosity.propose(
        coverage.measure_nodes(
            [
                concept("Dana", "person", "work", 3),
                concept("the review", "event", "work", 2),
                concept("the team", "group", "work", 2),
                concept("dread", "feeling", "work", 4),
                concept("my father", "person", "family", 1),
            ]
        )
    )
    found = [(p.topic.key, p.reason) for p in proposed]
    assert found[:4] == [(f"{a}.around", NOTHING_KNOWN) for a in coverage.AREAS if a not in ("work", "family")]  # fmt: skip
    assert found[4:] == [
        ("family.around", LITTLE_KNOWN),
        ("family.inner", NOTHING_KNOWN),
        # Enough is known of who and what is there at work; less of how it feels.
        ("work.inner", LITTLE_KNOWN),
    ]
    assert all(p.topic.tier == FEELINGS for p in proposed if p.topic.group == "inner")


def test_a_guess_does_not_make_an_area_known() -> None:
    proposed = curiosity.propose(
        coverage.measure_nodes([concept("shame", "feeling", "family", 5, status="hypothesis")])
    )
    assert ("family.around", NOTHING_KNOWN) in [(p.topic.key, p.reason) for p in proposed]
    assert "family.inner" not in [p.topic.key for p in proposed]


# --- The planner -----------------------------------------------------------------


def test_the_planner_runs_after_a_commit_and_puts_the_thinnest_first(seeded: uuid.UUID) -> None:
    rows = queue(seeded)
    with user_session(seeded) as session:
        thinnest = coverage.measure(load_graph(session)).thinnest()[0].area
    assert rows[0].life_area == thinnest == "love"
    assert [row.topic_key for row in rows[:2]] == ["love.around", "friendships.around"]
    assert {row.topic_key for row in rows} == {
        "love.around", "friendships.around", "self.around", "self.inner",
        "body_health.around", "body_health.inner", "family.around", "family.inner",
    }  # fmt: skip
    # Enough is known at work for him not to be curious about it.
    assert all(row.life_area != "work" for row in rows)
    assert [row.rank for row in rows] == list(range(len(rows)))
    assert all(row.run_id is not None and row.asked_at is None for row in rows)
    by_key = {row.topic_key: row for row in rows}
    assert by_key["love.around"].tier == LIGHT and by_key["family.inner"].tier == FEELINGS
    assert by_key["body_health.around"].tier == FEELINGS
    assert by_key["love.around"].reason == NOTHING_KNOWN
    assert by_key["family.around"].reason == LITTLE_KNOWN


def test_planning_twice_leaves_the_same_rows(seeded: uuid.UUID) -> None:
    before = [(row.id, row.topic_key, row.rank, row.reason) for row in queue(seeded)]
    with user_session(seeded) as session:
        assert curiosity.plan(session, seeded, None) == len(before)
        assert curiosity.plan(session, seeded, None) == len(before)
    assert [(row.id, row.topic_key, row.rank, row.reason) for row in queue(seeded)] == before


def test_a_change_the_owner_makes_plans_again_and_a_deleted_concept_is_not_counted(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    before = {row.topic_key: row.reason for row in queue(seeded)}
    assert before["family.around"] == LITTLE_KNOWN and "family.inner" in before
    for name in ("my father", "Father laughed at my school report at dinner, age nine"):
        mark = landmark(signed_in, name)
        done(signed_in, providers, signed_in.delete(f"{API}/nodes/{mark['id']}"))
    after = {row.topic_key: row.reason for row in queue(seeded)}
    # Nothing known is left in Family: only the guess, which is not something known.
    assert after["family.around"] == NOTHING_KNOWN and "family.inner" not in after
    mark_id = mark["id"]
    done(signed_in, providers, signed_in.post(f"{API}/nodes/{mark_id}/restore"))
    assert {row.topic_key: row.reason for row in queue(seeded)}["family.around"] == LITTLE_KNOWN


def test_one_users_queue_is_not_anothers(seeded: uuid.UUID, other_user_id: uuid.UUID) -> None:
    assert queue(seeded)
    assert queue(other_user_id, state=None) == []
    with companion_session(other_user_id) as session:
        assert curiosity.offered(session) == []


# --- Tiers -----------------------------------------------------------------------


def test_feelings_are_offered_only_after_a_committed_conversation(seeded: uuid.UUID) -> None:
    with companion_session(seeded) as session:
        assert curiosity.allowed_tiers(session) == {LIGHT}
        assert all(row.tier == LIGHT for row in curiosity.offered(session, limit=20))
    with user_session(seeded) as session:
        # The fixture's source stands in for a conversation that was committed.
        session.execute(update(Source).values(kind="chat"))
    with companion_session(seeded) as session:
        assert curiosity.allowed_tiers(session) == {LIGHT, FEELINGS}
        tiers = [row.tier for row in curiosity.offered(session, limit=20)]
        assert FEELINGS in tiers and curiosity.SENSITIVE not in tiers
    # Nothing proposes a sensitive subject, whatever the atlas holds.
    assert all(row.tier in (LIGHT, FEELINGS) for row in queue(seeded, state=None))


# --- What Ljós is shown, and what he does with it ----------------------------------


def test_in_the_curious_state_he_is_shown_at_most_two_candidates_thinnest_first(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    say(signed_in, curious(signed_in), OWNER_LINE)
    request = replies(providers)[0]
    lines = block_of(request)
    assert lines == [
        "- [Q1] Love: who and what is there. The atlas holds nothing here yet.",
        "- [Q2] Friendships: who and what is there. The atlas holds nothing here yet.",
    ]
    with user_session(seeded) as session:
        version = session.scalar(
            select(ConversationTurn.prompt_version).where(ConversationTurn.role == "ljos")
        )
    assert version is not None and "grounding_v4" in version
    assert version.endswith(f"+{curiosity.VERSION}")


def test_in_no_other_state_is_he_shown_the_queue(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    for state in ("listening", "playful", "quiet"):
        started = signed_in.post(f"{API}/conversations", json={"state": state}).json()["id"]
        say(signed_in, started, OWNER_LINE)
        signed_in.post(f"{API}/conversations/{started}/end")
    assert len(replies(providers)) == 3
    for request in replies(providers):
        assert block_of(request) == [] and "Curiosity." not in shown(request)
    with user_session(seeded) as session:
        versions = session.scalars(
            select(ConversationTurn.prompt_version).where(ConversationTurn.model.is_not(None))
        ).all()
    assert versions and all(curiosity.VERSION not in (version or "") for version in versions)


def test_he_asks_about_the_thinnest_region_and_the_candidate_leaves_the_queue(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    """Done when: Ljós asks about the thinnest region in a fixture atlas."""
    with user_session(seeded) as session:
        thinnest = coverage.measure(load_graph(session)).thinnest()[0].area
    model_of(providers).script = [asking("Q1", "Who is around you in love these days?")]
    events = say(signed_in, curious(signed_in), OWNER_LINE)
    turn = events[-1]["turn"]
    assert turn["text"] == "Who is around you in love these days?"
    asked = [row for row in queue(seeded, state="asked")]
    assert len(asked) == 1
    assert asked[0].life_area == thinnest and asked[0].topic_key == f"{thinnest}.around"
    assert str(asked[0].asked_turn_id) == turn["id"] and asked[0].asked_at is not None
    assert f"{thinnest}.around" not in keys(seeded)
    with user_session(seeded) as session:
        stored = session.get(ConversationTurn, uuid.UUID(turn["id"]))
        # A question from the queue is one he raised himself.
        assert stored is not None and stored.question == guard.NEW_TOPIC


def test_a_subject_he_asked_about_is_not_proposed_again_for_a_week(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers, owner_engine: Engine
) -> None:
    model_of(providers).script = [asking("Q1")]
    say(signed_in, curious(signed_in), OWNER_LINE)
    with user_session(seeded) as session:
        curiosity.plan(session, seeded, None)
    assert "love.around" not in keys(seeded) and keys(seeded)[0] == "friendships.around"
    with owner_engine.begin() as connection:
        connection.execute(
            text("UPDATE question_candidates SET asked_at = :then WHERE state = 'asked'"),
            {"then": datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=8)},
        )
    with user_session(seeded) as session:
        curiosity.plan(session, seeded, None)
    assert keys(seeded)[0] == "love.around"
    # What was asked is kept beside the new candidate.
    assert [row.topic_key for row in queue(seeded, state="asked")] == ["love.around"]


def test_asked_must_name_a_candidate_he_was_offered(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    model_of(providers).script = [asking("Q7"), asking("N1")]
    events = say(signed_in, curious(signed_in), OWNER_LINE)
    assert events[-1]["turn"]["text"] == SAFE_LISTENING_TEXT
    assert queue(seeded, state="asked") == []
    retry = replies(providers)[1].messages[-1].text
    assert guard.UNKNOWN_ASKED in retry


def test_a_candidate_can_never_back_a_claim_and_its_handle_is_never_shown() -> None:
    handles = Handles()
    handles.handle(NODE, uuid.uuid4(), "stated")
    question = handles.handle(QUESTION, uuid.uuid4())
    assert question == "Q1"
    claim = {**answer("You keep away from that part of your life.", [question])}
    refused = guard.check(claim, handles, OWNER_LINE)
    assert isinstance(refused, list) and guard.UNKNOWN_CITATION in refused
    shown_handle = guard.check(answer("What about [Q1]?", asked="Q1"), handles, OWNER_LINE)
    assert isinstance(shown_handle, list) and guard.HANDLE_IN_TEXT in shown_handle
    # A citable item is not a question he was offered.
    wrong_kind = guard.check(answer("And the rest of it?", asked="N1"), handles, OWNER_LINE)
    assert isinstance(wrong_kind, list) and guard.UNKNOWN_ASKED in wrong_kind


def test_a_mark_without_a_question_counts_for_nothing() -> None:
    handles = Handles()
    handles.handle(QUESTION, uuid.uuid4())
    said = guard.check(answer("That sounds like a full week.", asked="Q1"), handles, OWNER_LINE)
    assert isinstance(said, guard.Reply) and said.asked is None and said.question is None
    for nothing in ("none", "", " None ", None):
        checked = guard.check(answer("And then?", asked=nothing), handles, OWNER_LINE)
        assert isinstance(checked, guard.Reply) and checked.asked is None


def test_the_queue_is_never_written_by_a_reply_beyond_the_mark(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    before = len(queue(seeded, state=None))
    model_of(providers).script = [asking("Q2")]
    say(signed_in, curious(signed_in), OWNER_LINE)
    rows = queue(seeded, state=None)
    assert len(rows) == before
    assert [row.topic_key for row in rows if row.state == "asked"] == ["friendships.around"]
    with user_session(seeded) as session:
        assert session.scalar(select(func.count()).select_from(QuestionCandidate)) == before
