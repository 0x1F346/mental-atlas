"""Topic preferences (M15-T3, plan v2 sections 6, 7 and 8.7): "not now", "never" and
"welcome" in settings and from inside a conversation. Invented data only."""

import datetime
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from atlas.companion import curiosity, guard, topics
from atlas.companion.session import companion_session
from atlas.db.models import ConversationTurn, Job, Node, TopicPreference
from atlas.db.session import user_session
from atlas.journal import prompt as journal_prompt
from atlas.providers.base import ConversationRequest, Providers
from tests.conftest import run_pipeline
from tests.test_curiosity import OWNER_LINE, asking, block_of, curious, keys, queue
from tests.test_greeting import met
from tests.test_item_edits import done, landmark
from tests.test_memory import answer, model_of, replies, say, seeded, shown

__all__ = ["seeded"]

API = "/api/v1"


def put(client: TestClient, scope: str, target: str, preference: str | None, **more: Any) -> Any:
    body = {"scope": scope, "target": target, "preference": preference, **more}
    return client.put(f"{API}/topics", json=body)


def areas(client: TestClient) -> dict[str, str | None]:
    return {a["key"]: a["preference"] for a in client.get(f"{API}/topics").json()["areas"]}


def off_block(request: ConversationRequest) -> list[str]:
    """The lines of the Off-limits block of one request, without its heading."""
    for part in request.system:
        if part.text.startswith("Off limits."):
            return part.text.splitlines()[1:]
    return []


def stored(user_id: uuid.UUID) -> list[tuple[str, str, str, str]]:
    with user_session(user_id) as session:
        return [
            (row.scope, row.target, row.preference, row.origin)
            for row in session.scalars(select(TopicPreference).order_by(TopicPreference.target))
        ]


# --- Settings: GET and PUT /topics -----------------------------------------------


def test_topics_need_sign_in_and_the_csrf_token(client: TestClient, signed_in: TestClient) -> None:
    signed_in.headers.pop("x-csrf-token")
    refused = put(signed_in, "life_area", "family", "not_now")
    assert refused.status_code == 403
    signed_in.cookies.clear()
    assert signed_in.get(f"{API}/topics").status_code == 401


def test_every_life_area_is_listed_and_nothing_is_set_at_first(signed_in: TestClient) -> None:
    document = signed_in.get(f"{API}/topics").json()
    assert [a["key"] for a in document["areas"]] == [
        "love", "family", "friendships", "work", "body_health", "self",
    ]  # fmt: skip
    assert {a["preference"] for a in document["areas"]} == {None}
    assert document["areas"][4]["name"] == "Body and health" and document["others"] == []


def test_a_preference_is_set_changed_and_lifted(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    assert put(signed_in, "life_area", "family", "not_now").status_code == 200
    assert areas(signed_in)["family"] == "not_now"
    assert (
        put(signed_in, "life_area", "family", "never").json()["areas"][1]["preference"] == "never"
    )
    put(signed_in, "life_area", "work", "welcome")
    assert stored(account[0]) == [
        ("life_area", "family", "never", "settings"),
        ("life_area", "work", "welcome", "settings"),
    ]
    put(signed_in, "life_area", "family", None)
    assert areas(signed_in) == {
        "love": None, "family": None, "friendships": None, "work": "welcome",
        "body_health": None, "self": None,
    }  # fmt: skip
    # Lifting what was never said is not an error.
    assert put(signed_in, "life_area", "love", None).status_code == 200


def test_only_a_real_subject_can_be_named(signed_in: TestClient, seeded: uuid.UUID) -> None:
    for scope, target in (
        ("life_area", "money"),
        ("topic_key", "work.everything"),
        ("topic_key", "money.around"),
        ("node", "not-an-id"),
        ("node", str(uuid.uuid4())),
    ):
        refused = put(signed_in, scope, target, "not_now")
        assert refused.status_code == 422, (scope, target)
        assert refused.json()["error"]["code"] == "unknown_topic"
    assert put(signed_in, "life_area", "family", "sometimes").status_code == 422
    assert stored(seeded) == []


def test_one_concept_and_one_topic_can_be_put_off_limits_and_are_named_in_words(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    dana = landmark(signed_in, "Dana")
    put(signed_in, "node", dana["id"], "not_now")
    document = put(signed_in, "topic_key", "family.inner", "never").json()
    assert [(o["scope"], o["label"], o["preference"]) for o in document["others"]] == [
        ("node", "Dana", "not_now"),
        ("topic_key", "Family: how it feels and what matters there", "never"),
    ]
    # A concept the owner deletes is no longer named anywhere (rule 19).
    done(signed_in, providers, signed_in.delete(f"{API}/nodes/{dana['id']}"))
    assert [o["scope"] for o in signed_in.get(f"{API}/topics").json()["others"]] == ["topic_key"]
    with companion_session(seeded) as session:
        assert "Dana" not in (topics.block(session) or "")
    # And one that is already deleted cannot be named.
    assert put(signed_in, "node", dana["id"], "never").status_code == 422


def test_a_not_now_with_a_date_ends_by_itself(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    soon = datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=3)
    put(signed_in, "life_area", "love", "not_now", until=soon.isoformat())
    assert areas(signed_in)["love"] == "not_now"
    with user_session(account[0]) as session:
        assert topics.off_limits(session).areas == {"love"}
        session.execute(
            update(TopicPreference).values(until=func.now() - datetime.timedelta(minutes=1))
        )
    assert areas(signed_in)["love"] is None
    with user_session(account[0]) as session:
        assert not topics.off_limits(session)
    assert (
        put(signed_in, "life_area", "love", "not_now", until="2031-01-01T00:00:00").status_code
        == 422
    )


def test_one_users_preferences_are_not_anothers(
    signed_in: TestClient, account: tuple[uuid.UUID, str], other_user_id: uuid.UUID
) -> None:
    put(signed_in, "life_area", "family", "not_now")
    with user_session(other_user_id) as session:
        assert session.scalar(select(func.count()).select_from(TopicPreference)) == 0
        assert not topics.off_limits(session)


# --- The queue keeps to them -----------------------------------------------------


def test_not_now_holds_at_once_and_the_worker_takes_it_out_of_the_queue(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    assert keys(seeded)[:2] == ["love.around", "friendships.around"]
    put(signed_in, "life_area", "love", "not_now")
    # Before the worker has run: the row is still there, and he is not offered it.
    assert "love.around" in keys(seeded)
    with companion_session(seeded) as session:
        assert [row.topic_key for row in curiosity.offered(session)] == [
            "friendships.around",
            "self.around",
        ]
    with user_session(seeded) as session:
        waiting = session.scalars(select(Job).where(Job.status == "queued")).all()
        assert [job.payload["action"] for job in waiting] == [curiosity.PLAN_ACTION]
    run_pipeline(providers)
    assert all(not key.startswith("love.") for key in keys(seeded))
    # Lifting it brings the subject back, at the front where it was.
    put(signed_in, "life_area", "love", None)
    run_pipeline(providers)
    assert keys(seeded)[0] == "love.around"


def test_never_and_a_single_topic_are_kept_out_and_welcome_comes_first(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    put(signed_in, "life_area", "love", "never")
    put(signed_in, "topic_key", "family.inner", "not_now")
    put(signed_in, "life_area", "self", "welcome")
    run_pipeline(providers)
    found = keys(seeded)
    assert found[:2] == ["self.around", "self.inner"] and found[2] == "friendships.around"
    assert "family.around" in found and "family.inner" not in found
    assert all(not key.startswith("love.") for key in found)
    rows = queue(seeded)
    assert [row.rank for row in rows] == list(range(len(rows)))


def test_he_is_told_what_is_off_limits_in_every_state(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    put(signed_in, "life_area", "family", "not_now")
    put(signed_in, "topic_key", "work.inner", "never")
    put(signed_in, "topic_key", "family.around", "not_now")
    put(signed_in, "life_area", "self", "welcome")
    for state in ("listening", "quiet", "curious"):
        started = signed_in.post(f"{API}/conversations", json={"state": state}).json()["id"]
        say(signed_in, started, OWNER_LINE)
        signed_in.post(f"{API}/conversations/{started}/end")
    for request in replies(providers):
        # The whole area covers its topics; a welcome subject is not off limits.
        assert off_block(request) == [
            "- Family",
            "- Work & Interests: how it feels and what matters there",
        ]
    assert all("family" not in line.lower() for line in block_of(replies(providers)[2]))
    with user_session(seeded) as session:
        versions = session.scalars(
            select(ConversationTurn.prompt_version).where(ConversationTurn.model.is_not(None))
        ).all()
    assert len(versions) == 3 and all(topics.VERSION in (v or "") for v in versions)


def test_with_nothing_off_limits_there_is_no_block(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    put(signed_in, "life_area", "self", "welcome")
    say(signed_in, curious(signed_in), OWNER_LINE)
    request = replies(providers)[0]
    assert off_block(request) == [] and "Off limits." not in shown(request)


# --- "Not now" from inside a conversation ------------------------------------------


def test_a_reply_that_asked_from_the_queue_says_what_it_asked_about(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    model_of(providers).script = [asking("Q1"), answer("Thank you for telling me.")]
    conversation = curious(signed_in)
    events = say(signed_in, conversation, OWNER_LINE)
    assert events[-1]["turn"]["asked"] == {"life_area": "love", "name": "Love", "declined": False}
    plain = say(signed_in, conversation, "It is mostly quiet there.")
    assert "asked" not in plain[-1]["turn"] and "not_now" not in plain[-1]
    # The button under the question: the owner's own press, stored as said in conversation.
    pressed = put(signed_in, "life_area", "love", "not_now", origin="conversation")
    assert pressed.status_code == 200
    assert stored(seeded) == [("life_area", "love", "not_now", "conversation")]
    turns = signed_in.get(f"{API}/conversations/{conversation}").json()["turns"]
    assert [t.get("asked") for t in turns if t["role"] == "ljos"] == [
        {"life_area": "love", "name": "Love", "declined": True},
        None,
    ]


def test_not_now_in_the_owners_words_is_remembered_and_he_lets_it_go(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    model_of(providers).script = [asking("Q1"), answer("All right.")]
    conversation = curious(signed_in)
    say(signed_in, conversation, OWNER_LINE)
    events = say(signed_in, conversation, "Not now, I would rather not get into that.")
    # The screen is told, so the preference is never stored silently.
    assert events[-1]["not_now"] == "Love" and events[-1]["turn"]["text"] == "All right."
    assert stored(seeded) == [("life_area", "love", "not_now", "conversation")]
    request = replies(providers)[1]
    rules = request.system[1].text
    assert topics.DECLINED_LINE.format(subject="Love") in rules
    assert off_block(request) == ["- Love"]
    # He raised a subject in his last reply, so this one is offered none (section 8.5).
    assert block_of(request) == []
    # From the next reply on, what he is offered leaves that part of life out.
    say(signed_in, conversation, "The day itself was fine.")
    assert block_of(replies(providers)[2]) == [
        "- [Q1] Friendships: who and what is there. The atlas holds nothing here yet.",
        "- [Q2] Self: who and what is there. The atlas holds only a little here.",
    ]
    assert areas(signed_in)["love"] == "not_now"


def test_the_same_words_after_any_other_reply_set_nothing(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    model_of(providers).script = [answer("How was the rest of the day?", question="follow")]
    conversation = curious(signed_in)
    say(signed_in, conversation, OWNER_LINE)
    events = say(signed_in, conversation, "Not now.")
    assert "not_now" not in events[-1] and stored(seeded) == []
    # Nor does an ordinary answer to a question from the queue.
    signed_in.post(f"{API}/conversations/{conversation}/end")
    model_of(providers).script = [asking("Q1")]
    again = curious(signed_in)
    say(signed_in, again, OWNER_LINE)
    events = say(signed_in, again, "Nobody at the moment, and that is fine.")
    assert "not_now" not in events[-1] and stored(seeded) == []


def test_a_not_now_from_a_conversation_never_loosens_what_the_owner_set(
    account: tuple[uuid.UUID, str],
) -> None:
    user_id = account[0]
    with companion_session(user_id) as session:
        assert topics.say_not_now(session, user_id, "love") is True
        assert topics.say_not_now(session, user_id, "love") is False
        assert topics.say_not_now(session, user_id, "money") is False
    with user_session(user_id) as session:
        topics.set_preference(session, user_id, "life_area", "love", "never")
        topics.set_preference(session, user_id, "life_area", "work", "welcome")
    with companion_session(user_id) as session:
        assert topics.say_not_now(session, user_id, "love") is False
        # What was welcome and is now declined is closed.
        assert topics.say_not_now(session, user_id, "work") is True
    assert stored(user_id) == [
        ("life_area", "love", "never", "settings"),
        ("life_area", "work", "not_now", "conversation"),
    ]


# --- The journal's prompt ----------------------------------------------------------


def test_the_journal_prompt_draws_on_the_queue_and_keeps_to_not_now(
    signed_in: TestClient, seeded: uuid.UUID, providers: Providers
) -> None:
    met(seeded)
    offered = signed_in.get(f"{API}/journal").json()["prompt"]
    assert offered == {
        "kind": "curiosity",
        "text": "I know little about love and closeness so far. Who and what is part of it these days?",
    }
    put(signed_in, "life_area", "love", "not_now")
    offered = signed_in.get(f"{API}/journal").json()["prompt"]
    assert offered["kind"] == "curiosity" and "your friendships" in offered["text"]
    # A line an entry was written from is not offered again while another is free.
    entry = signed_in.post(f"{API}/journal", json={"way": "guided"}).json()
    assert entry["prompt"] == offered["text"]
    assert (
        "the time you have to yourself" in signed_in.get(f"{API}/journal").json()["prompt"]["text"]
    )
    for line in journal_prompt.CURIOSITY_LINES.values():
        for words in journal_prompt.AREA_WORDS.values():
            assert not guard.reproaches(line.format(area=words))


def test_a_deleted_concepts_name_is_never_in_the_off_limits_block(
    signed_in: TestClient, seeded: uuid.UUID
) -> None:
    dana = landmark(signed_in, "Dana")
    put(signed_in, "node", dana["id"], "not_now")
    with companion_session(seeded) as session:
        assert (topics.block(session) or "").splitlines()[1:] == ["- Dana"]
    with user_session(seeded) as session:
        session.execute(
            update(Node).where(Node.id == uuid.UUID(dana["id"])).values(deleted_at=func.now())
        )
    with companion_session(seeded) as session:
        assert topics.block(session) is None
