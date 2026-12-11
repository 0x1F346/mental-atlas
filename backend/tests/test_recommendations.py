"""Recommendations (M27-T3, T4; plan v2 section 9.10). Invented data and the fakes
only: every title and creator here is made up, and no search is reached."""

import datetime
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from atlas.db.models import LibraryItem, Node, Recommendation, Run
from atlas.db.session import user_session
from atlas.library import recommend
from atlas.providers.base import NoTitleSearch, Providers, TitleQuery, ToolCall
from atlas.providers.fakes import FakeExtractionModel, FakeTitleSearch
from atlas.settings import get_settings
from tests.conftest import run_pipeline
from tests.support import Builder

API = "/api/v1"
UTC = datetime.UTC
SHOWN = [
    recommend.Shown("N1", uuid.uuid4(), "feeling", "dread"),
    recommend.Shown("N2", uuid.uuid4(), "need", "rest"),
]
GOOD: dict[str, Any] = {
    "kind": "book",
    "title": "The Invented Book of Rest",
    "creator": "A. N. Author",
    "reason": "It is about rest, which you have named as a need.",
    "cites": ["N2"],
}


def _model(providers: Providers) -> FakeExtractionModel:
    assert isinstance(providers.extraction, FakeExtractionModel)
    return providers.extraction


def _titles(providers: Providers) -> FakeTitleSearch:
    assert isinstance(providers.titles, FakeTitleSearch)
    return providers.titles


def _atlas(user_id: uuid.UUID) -> dict[str, uuid.UUID]:
    with user_session(user_id) as session:
        built = Builder(session, user_id).source("An invented session", datetime.datetime.now(UTC))
        ids = {
            "dread": built.node("feeling", "dread").id,
            "rest": built.node("need", "rest").id,
            "Ada": built.node("person", "Ada").id,
        }
        session.flush()
        return ids


def _calls(providers: Providers) -> list[ToolCall]:
    return [call for call in _model(providers).calls if call.purpose == recommend.PURPOSE]


def _suggest(client: TestClient, providers: Providers) -> dict[str, Any]:
    asked = client.post(f"{API}/recommendations")
    assert asked.status_code == 202, asked.json()
    run_pipeline(providers)
    return dict(client.get(f"{API}/recommendations").json())


# --- The checks in code ----------------------------------------------------------------


def test_a_proposal_is_kept_only_with_a_title_a_creator_and_something_it_cites() -> None:
    kept, refused = recommend.check_one(GOOD, SHOWN)
    assert kept is not None and refused == []
    assert kept.cited == (SHOWN[1].id,)
    for change, why in (
        ({"title": " "}, recommend.NO_TITLE),
        ({"creator": ""}, recommend.NO_CREATOR),
        ({"reason": ""}, recommend.NO_REASON),
        ({"cites": []}, recommend.NO_CITATION),
        ({"cites": ["N9"]}, recommend.UNKNOWN_CITATION),
        ({"reason": "It speaks to [N2], which you named."}, recommend.HANDLE_IN_TEXT),
        ({"reason": "It will help you rest."}, recommend.CLAIM),
        ({"reason": "This book heals what rest cannot."}, recommend.CLAIM),
        ({"reason": "x" * 301}, recommend.REASON_TOO_LONG),
    ):
        kept, refused = recommend.check_one({**GOOD, **change}, SHOWN)
        assert kept is None and why in refused, change
    assert recommend.check_one("not an object", SHOWN)[0] is None
    assert recommend.check_one({**GOOD, "kind": "game"}, SHOWN)[0].kind == "other"  # type: ignore[union-attr]


def test_a_reason_goes_through_the_checks_on_ljoss_words() -> None:
    diagnosis = {**GOOD, "reason": "You have an anxiety disorder, and this is about that."}
    kept, refused = recommend.check_one(diagnosis, SHOWN)
    assert kept is None and refused


def test_two_spellings_of_one_title_are_one_title() -> None:
    assert recommend.identity("The Invented Book: of Rest ", "A. N.  Author") == recommend.identity(
        "the invented book of rest", "a n author"
    )


# --- The job --------------------------------------------------------------------------


def test_a_recommendation_shows_the_atlas_items_behind_it(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    """M27's exit condition, first half."""
    ids = _atlas(account[0])
    found = _suggest(signed_in, providers)
    assert found["suggesting"] is False and found["last_outcome"] == "suggested"
    assert found["recommendations"]
    known = {str(ids["dread"]), str(ids["rest"])}
    for one in found["recommendations"]:
        assert one["title"] and one["creator"] and one["reason"]
        assert one["cited"] and {item["id"] for item in one["cited"]} <= known
        assert all(item["status_line"] for item in one["cited"])
    # The model was shown names and kinds; never a person.
    (call,) = _calls(providers)
    shown = "\n".join(block.text for block in call.user)
    assert "dread" in shown and "rest" in shown and "Ada" not in shown
    # Stored under a run, and goes with it.
    with user_session(account[0]) as session:
        run = session.scalars(select(Run).where(Run.kind == recommend.RUN_KIND)).one()
        rows = session.scalars(select(Recommendation)).all()
        assert rows and all(row.run_id == run.id for row in rows)
        assert run.prompt_version == recommend.version()
        session.delete(run)
        session.flush()
        assert session.scalars(select(Recommendation.id)).all() == []


def test_no_fixture_run_produces_a_title_that_fails_the_existence_check(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    """M27's exit condition, second half. The fake model proposes one title the search
    does not know, as a model that invents one would: it is dropped."""
    _atlas(account[0])
    found = _suggest(signed_in, providers)
    asked = _titles(providers).asked
    proposed = {(query.title, query.creator) for query in asked}
    shown = {(one["title"], one["creator"]) for one in found["recommendations"]}
    assert shown and shown < proposed
    for one in found["recommendations"]:
        assert _titles(providers).exists(TitleQuery(one["kind"], one["title"], one["creator"]))
    dropped = proposed - shown
    assert dropped and all(
        not _titles(providers).exists(TitleQuery("book", title, creator))
        for title, creator in dropped
    )
    with user_session(account[0]) as session:
        stored = {(row.title, row.creator) for row in session.scalars(select(Recommendation))}
        run = session.scalars(select(Run).where(Run.kind == recommend.RUN_KIND)).one()
        assert stored == shown
        assert (run.usage or {})["not_found"] == len(dropped)
        # The codes are kept; the titles that were dropped are not.
        assert run.raw_output == {"refused": [recommend.NOT_FOUND] * len(dropped)}


def test_the_search_is_given_the_title_and_creator_and_nothing_of_the_owners(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    _atlas(account[0])
    _suggest(signed_in, providers)
    asked = _titles(providers).asked
    assert asked
    for query in asked:
        assert set(vars(query)) == {"kind", "title", "creator"}
        said = f"{query.kind} {query.title} {query.creator}".lower()
        assert "dread" not in said and "ada" not in said.split()


def test_when_the_search_cannot_be_asked_nothing_is_shown(
    account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    """Live providers have no title search until the owner chooses one."""
    _atlas(account[0])
    with user_session(account[0]) as session:
        run = recommend.run(
            session, account[0], providers.extraction, NoTitleSearch(), get_settings()
        )
        assert (run.usage or {})["stored"] == 0 and (run.usage or {})["not_checked"] > 0
        assert session.scalars(select(Recommendation.id)).all() == []
        assert recommend.last_outcome(session) == "unchecked"
    # No title could have been kept, so the model was not asked (or paid) for any.
    assert _calls(providers) == []


def test_with_nothing_in_the_atlas_no_model_is_asked(
    signed_in: TestClient, providers: Providers
) -> None:
    found = _suggest(signed_in, providers)
    assert found["recommendations"] == [] and found["last_outcome"] == "nothing"
    assert _calls(providers) == []


def test_a_bad_proposal_is_dropped_and_its_words_are_not_kept(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    _atlas(account[0])
    _model(providers).handlers[recommend.PURPOSE] = lambda request: {
        "suggestions": [
            {**GOOD, "cites": ["N1"], "reason": "It will help you with the dread."},
            {**GOOD, "title": "Another Invented Title", "cites": []},
            "nonsense",
        ]
    }
    found = _suggest(signed_in, providers)
    assert found["recommendations"] == [] and found["last_outcome"] == "refused"
    assert _titles(providers).asked == []
    with user_session(account[0]) as session:
        run = session.scalars(select(Run).where(Run.kind == recommend.RUN_KIND)).one()
        assert "help you" not in repr(run.raw_output)


# --- Save and dismiss (M27-T4) -----------------------------------------------------------


def test_saving_makes_a_library_item_and_dismissing_keeps_the_title_from_coming_back(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    _atlas(account[0])
    first = _suggest(signed_in, providers)["recommendations"]
    assert len(first) >= 2
    saved, dismissed = first[0], first[1]
    answer = signed_in.post(f"{API}/recommendations/{saved['id']}", json={"action": "save"})
    assert answer.status_code == 200 and answer.json()["state"] == "saved"
    item = signed_in.get(f"{API}/library/{answer.json()['library_item_id']}").json()
    assert (item["title"], item["creator"], item["state"]) == (
        saved["title"],
        saved["creator"],
        "want",
    )
    # The reason was the model's; the owner's own reason starts empty.
    assert item["why"] == ""
    gone = signed_in.post(f"{API}/recommendations/{dismissed['id']}", json={"action": "dismiss"})
    assert gone.json() == {"state": "dismissed", "library_item_id": None}
    again = signed_in.post(f"{API}/recommendations/{saved['id']}", json={"action": "dismiss"})
    assert (again.status_code, again.json()["error"]["code"]) == (409, "already_decided")
    left = signed_in.get(f"{API}/recommendations").json()["recommendations"]
    assert {one["id"] for one in left} == {one["id"] for one in first[2:]}

    # Asked again, the same titles come from the model and none is stored twice.
    for one in left:
        signed_in.post(f"{API}/recommendations/{one['id']}", json={"action": "dismiss"})
    after = _suggest(signed_in, providers)
    assert after["recommendations"] == [] and after["last_outcome"] == "refused"
    with user_session(account[0]) as session:
        titles = [row.title for row in session.scalars(select(Recommendation))]
        assert len(titles) == len(set(titles)) == len(first)
        assert [row.title for row in session.scalars(select(LibraryItem))] == [saved["title"]]


def test_a_title_already_in_the_library_is_not_suggested(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    _atlas(account[0])
    known = sorted(_titles(providers).known)[0]
    made = signed_in.post(f"{API}/library", json={"title": known[0].upper(), "kind": "book"})
    assert made.status_code == 201
    found = _suggest(signed_in, providers)["recommendations"]
    assert recommend.identity(known[0], "")[0] not in {
        recommend.identity(one["title"], "")[0] for one in found
    }


def test_a_recommendation_resting_on_a_deleted_item_is_not_shown_or_counted(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    """Rule 19: its reason may speak of what is gone, so one deleted item hides it."""
    ids = _atlas(account[0])
    before = _suggest(signed_in, providers)["recommendations"]
    assert before
    gone = uuid.UUID(before[0]["cited"][0]["id"])
    assert gone in ids.values()
    with user_session(account[0]) as session:
        session.execute(
            update(Node)
            .where(Node.id == gone)
            .values(deleted_at=datetime.datetime.now(UTC), deleted_reason="other")
        )

    after = signed_in.get(f"{API}/recommendations").json()["recommendations"]

    assert all(str(gone) not in {c["id"] for c in one["cited"]} for one in after)
    assert len(after) < len(before)
    with user_session(account[0]) as session:
        # What is hidden is not waiting for an answer: there is nothing to press.
        assert recommend.waiting(session) == len(after)


def test_asking_twice_queues_once_and_too_many_waiting_is_refused(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    ids = _atlas(account[0])
    assert signed_in.post(f"{API}/recommendations").json() == {"queued": True}
    assert signed_in.post(f"{API}/recommendations").json() == {"queued": False}
    assert signed_in.get(f"{API}/recommendations").json()["suggesting"] is True
    run_pipeline(providers)
    with user_session(account[0]) as session:
        run = session.scalars(select(Run).where(Run.kind == recommend.RUN_KIND)).one()
        for place in range(recommend.MAX_NEW):
            session.add(
                Recommendation(
                    user_id=account[0],
                    kind="book",
                    title=f"Invented Title {place}",
                    creator="A. N. Author",
                    reason="An invented reason.",
                    cited_node_ids=[str(ids["rest"])],
                    run_id=run.id,
                )
            )
    full = signed_in.post(f"{API}/recommendations")
    assert (full.status_code, full.json()["error"]["code"]) == (409, "too_many_waiting")


def test_one_owner_never_sees_anothers_recommendations(
    signed_in: TestClient,
    account: tuple[uuid.UUID, str],
    other_user_id: uuid.UUID,
    providers: Providers,
) -> None:
    _atlas(account[0])
    assert _suggest(signed_in, providers)["recommendations"]
    with user_session(other_user_id) as session:
        assert recommend.listing(session) == []
