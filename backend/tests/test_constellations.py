"""Constellations: how the map is gathered, what the owner calls one and wrote on it,
and Ljós citing them without writing anything (D-137). Invented data only."""

import json
import re
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from atlas.companion import guard, topics
from atlas.companion.context import CONSTELLATIONS_HEAD, build_context, retrieved_block
from atlas.companion.handles import CONSTELLATION, Handles, Item
from atlas.companion.retrieval import CONSTELLATIONS, retrieve
from atlas.companion.session import companion_session
from atlas.constellations import store
from atlas.constellations.gather import HUB, MOST_AROUND, THEME, Mark, ThemeIn, gather
from atlas.db.models import Constellation, ConstellationEdit, ConversationTurn, Node
from atlas.db.session import user_session
from atlas.graph.store import load_graph
from atlas.providers.base import ConversationRequest, Providers
from atlas.providers.fakes import ScriptedConversationModel
from tests.test_atlas_views import build, map_of

API = "/api/v1"
# The fake embedder matches on shared words, so the message names what it looks for.
ABOUT_REVIEWS = "I felt dread before the review with Dana, went quiet, and then felt relief."
NAME = "The review weeks"
NOTE = "An invented note: these all come up in the same fortnight."
AREAS = ("love", "family", "friendships", "work", "body_health", "self")


def ids(count: int) -> list[uuid.UUID]:
    return [uuid.UUID(int=number + 1) for number in range(count)]


def marks(count: int, area: str = "work") -> list[Mark]:
    return [Mark(node_id, f"r{index}", area, 1) for index, node_id in enumerate(ids(count))]


def ring(count: int) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """Every concept tied to the first, and to the one after it."""
    nodes = ids(count)
    spokes = [(nodes[0], other) for other in nodes[1:]]
    return spokes + [(nodes[i], nodes[i + 1]) for i in range(1, count - 1)]


# --- How the map is gathered ---------------------------------------------------


def test_a_theme_is_a_constellation_of_its_members_in_its_own_part_of_life() -> None:
    a, b, far = ids(3)
    theme = ThemeIn(uuid.uuid4(), "Being on call", "work", [a, b, far])
    found = gather(
        [Mark(a, "a", "work", 2), Mark(b, "b", "work", 1), Mark(far, "far", "family", 5)],
        [],
        [theme],
        AREAS,
    )
    (one,) = found
    assert (one.anchor_kind, one.anchor_id, one.life_area) == (THEME, theme.id, "work")
    assert (one.theme_name, one.around, one.member_ids) == ("Being on call", "Around a", (a, b))


def test_what_no_theme_holds_gathers_around_what_most_of_it_is_connected_to() -> None:
    alone = Mark(uuid.uuid4(), "alone", "work", 9)
    found = gather([*marks(5), alone], ring(5), [], AREAS)
    (one,) = found
    assert (one.anchor_kind, one.anchor_id, one.around) == (HUB, ids(5)[0], "Around r0")
    assert one.theme_name is None and set(one.member_ids) == set(ids(5))
    # The same map always gives the same constellations.
    assert found == gather([alone, *reversed(marks(5))], list(reversed(ring(5))), [], AREAS)


def test_two_connected_concepts_are_not_yet_a_constellation() -> None:
    a, b = ids(2)
    assert gather(marks(2), [(a, b), (b, a), (a, a)], [], AREAS) == []
    # And nothing is gathered across two parts of life.
    c = Mark(uuid.uuid4(), "c", "family", 1)
    assert gather([*marks(2), c], [(a, b), (a, c.id), (b, c.id)], [], AREAS) == []


def test_a_crowd_is_split_and_no_concept_is_in_two_constellations() -> None:
    found = gather(marks(60), ring(60), [], AREAS)
    assert len(found) > 1
    assert max(len(one.member_ids) for one in found) <= MOST_AROUND
    members = [node_id for one in found for node_id in one.member_ids]
    assert len(members) == len(set(members))


# --- The owner's name and note -------------------------------------------------


def constellation(doc: dict[str, Any], member: str) -> dict[str, Any]:
    """The constellation that holds the concept with this name."""
    node_id = next(mark["id"] for mark in doc["landmarks"] if mark["name"] == member)
    found: dict[str, Any] = next(
        one for one in doc["constellations"] if node_id in one["member_ids"]
    )
    return found


def put(client: TestClient, constellation_id: str, **body: str | None) -> Any:
    return client.put(f"{API}/map/constellations/{constellation_id}", json=body)


def test_the_map_carries_its_constellations(signed_in: TestClient, providers: Providers) -> None:
    build(signed_in, providers)
    doc = map_of(signed_in)
    by_id = {mark["id"]: mark for mark in doc["landmarks"]}
    assert doc["constellations"]
    seen: set[str] = set()
    for one in doc["constellations"]:
        assert len(one["member_ids"]) >= 2 and not seen & set(one["member_ids"])
        seen |= set(one["member_ids"])
        # Every member is on the map, in the constellation's own part of life, and is
        # never the owner.
        assert all(by_id[i]["life_area"] == one["life_area"] for i in one["member_ids"])
        assert not any(by_id[i]["is_self"] for i in one["member_ids"])
        assert (one["owner_name"], one["note"]) == (None, None)
    themed = constellation(doc, "Dana")
    theme = next(t for t in doc["territories"] if t["id"] == themed["theme_id"])
    assert themed["id"] == theme["id"] and themed["name"] == theme["name"]
    assert themed["plain_name"].startswith("Around ")
    # Reading the map again gives the same ones.
    assert map_of(signed_in)["constellations"] == doc["constellations"]


def test_the_owner_names_a_constellation_and_writes_on_it_and_every_change_is_logged(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    build(signed_in, providers)
    before = constellation(map_of(signed_in), "Dana")
    saved = put(signed_in, before["id"], name=f"  {NAME} ", note=NOTE)
    assert saved.status_code == 200
    assert saved.json() == {
        **before, "name": NAME, "plain_name": NAME, "owner_name": NAME, "note": NOTE,
    }  # fmt: skip
    assert constellation(map_of(signed_in), "Dana") == saved.json()

    # Saying the same again changes nothing and logs nothing.
    assert put(signed_in, before["id"], name=NAME, note=NOTE).json() == saved.json()
    # Taking the name away gives back the name it had; the note stays.
    cleared = put(signed_in, before["id"], name="", note=NOTE).json()
    assert cleared == {**before, "note": NOTE}

    with user_session(account[0]) as session:
        (row,) = session.scalars(select(Constellation)).all()
        assert (row.anchor_kind, str(row.anchor_id)) == ("theme", before["id"])
        assert [str(i) for i in row.member_ids] == before["member_ids"]
        log = session.scalars(select(ConstellationEdit).order_by(ConstellationEdit.id)).all()
        assert [(entry.before, entry.after) for entry in log] == [
            ({"name": None, "note": None}, {"name": NAME, "note": NOTE}),
            ({"name": NAME, "note": NOTE}, {"name": None, "note": NOTE}),
        ]
        assert {entry.constellation_id for entry in log} == {row.id}
        # Naming a constellation changes nothing in the atlas itself.
        assert session.scalar(select(func.count()).select_from(Node).where(Node.name == NAME)) == 0

    assert put(signed_in, str(uuid.uuid4()), name=NAME).status_code == 404
    assert put(signed_in, before["id"], name="n" * 81).status_code == 422
    assert put(signed_in, before["id"], note="n" * 2001).status_code == 422


def test_the_owners_words_follow_a_constellation_whose_middle_has_moved(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    build(signed_in, providers)
    named = constellation(map_of(signed_in), "Dana")
    other = constellation(map_of(signed_in), "my mum")
    put(signed_in, named["id"], name=NAME, note=NOTE)
    with user_session(account[0]) as session:
        # As if the theme had been found again under another id.
        session.execute(update(Constellation).values(anchor_id=uuid.uuid4()))
    doc = map_of(signed_in)
    assert constellation(doc, "Dana")["owner_name"] == NAME
    assert constellation(doc, "my mum") == other
    # Writing on it again brings the row to where the constellation is now.
    put(signed_in, named["id"], name=NAME, note=None)
    with user_session(account[0]) as session:
        (row,) = session.scalars(select(Constellation)).all()
        assert (str(row.anchor_id), row.note) == (named["id"], None)
        # With most of what it was written about gone, the words are not shown on
        # whatever is left there.
        row.member_ids = [uuid.uuid4() for _ in range(5)]
        row.anchor_id = uuid.uuid4()
    assert constellation(map_of(signed_in), "Dana")["owner_name"] is None


def test_a_deleted_concept_is_in_no_constellation_at_once(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    build(signed_in, providers)
    before = constellation(map_of(signed_in), "Dana")
    with user_session(account[0]) as session:
        gone = session.scalar(select(Node.id).where(Node.name == "dread"))
        assert str(gone) in before["member_ids"]
        session.execute(update(Node).where(Node.id == gone).values(deleted_at=func.now()))
    doc = map_of(signed_in)
    assert str(gone) not in [i for one in doc["constellations"] for i in one["member_ids"]]
    assert set(constellation(doc, "Dana")["member_ids"]) == set(before["member_ids"]) - {str(gone)}


def test_another_owner_sees_none_of_it(
    signed_in: TestClient,
    account: tuple[uuid.UUID, str],
    other_user_id: uuid.UUID,
    providers: Providers,
) -> None:
    build(signed_in, providers)
    put(signed_in, constellation(map_of(signed_in), "Dana")["id"], name=NAME, note=NOTE)
    with user_session(other_user_id) as session:
        assert session.scalars(select(Constellation)).all() == []
        assert session.scalars(select(ConstellationEdit)).all() == []
        assert store.load(session, load_graph(session)) == []


# --- Ljós ----------------------------------------------------------------------


def model_of(providers: Providers) -> ScriptedConversationModel:
    assert isinstance(providers.conversation, ScriptedConversationModel)
    return providers.conversation


def handle_of(request: ConversationRequest, fragment: str) -> str:
    for line in "\n".join(block.text for block in request.system).splitlines():
        found = re.search(r"\[(K\d+)\]", line)
        if found and fragment in line:
            return found.group(1)
    raise AssertionError("no constellation line with that fragment was in the context")


def say(client: TestClient, words: str) -> list[dict[str, Any]]:
    conversation = client.post(f"{API}/conversations", json={}).json()["id"]
    sent = client.post(f"{API}/conversations/{conversation}/turns", json={"text": words})
    assert sent.status_code == 200
    return [json.loads(line) for line in sent.text.splitlines()]


def test_ljos_is_given_the_constellations_that_hold_what_was_found(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    build(signed_in, providers)
    named = constellation(map_of(signed_in), "Dana")
    with companion_session(account[0]) as session:
        found = retrieve(session, providers.embedder, ABOUT_REVIEWS)
        assert 0 < len(found.constellations) <= CONSTELLATIONS
        first = found.constellations[0]
        assert (str(first.id), first.named_by, first.note) == (named["id"], "theme", None)
        assert {"Dana", "dread", "going quiet", "relief"} <= set(first.members)
        block = retrieved_block(found, Handles(), 4000)
        assert CONSTELLATIONS_HEAD in block
        assert f'- [K1] "{named["name"]}" (a theme found by analysis; hypothesis:' in block
        # With nothing found there is no such part.
        nothing = retrieve(session, providers.embedder, "zzz qqq")
        assert nothing.constellations == []
        assert CONSTELLATIONS_HEAD not in retrieved_block(nothing, Handles(), 4000)

    put(signed_in, named["id"], name=NAME, note=NOTE)
    with companion_session(account[0]) as session:
        found = retrieve(session, providers.embedder, ABOUT_REVIEWS)
        first = found.constellations[0]
        assert (first.name, first.named_by, first.note) == (NAME, "owner", NOTE)
        handles = Handles()
        block = retrieved_block(found, handles, 4000)
        line = block[block.index("- [K1]") :]
        assert line.startswith(f'- [K1] "{NAME}" (named by the owner): ')
        assert f'The owner\'s note on it: "{NOTE}"' in line
        assert handles.get("K1") == Item(CONSTELLATION, first.id, "hypothesis")
        context = build_context("listening", [], session=session, found=found)
        assert "constellations_v2" in context.prompt_version
        # Reading for a reply wrote nothing (rule 12).
        assert not session.new and not session.dirty
    with user_session(account[0]) as session:
        assert session.scalar(select(func.count()).select_from(Constellation)) == 1
        assert session.scalar(select(func.count()).select_from(ConstellationEdit)) == 1


def test_a_reply_that_cites_a_constellation_is_worded_as_a_guess_and_its_citation_is_checked(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    build(signed_in, providers)
    named = constellation(map_of(signed_in), "Dana")
    put(signed_in, named["id"], name=NAME, note=NOTE)
    wording = [
        "Dread, going quiet and relief belong together.",
        "I wonder whether dread, going quiet and relief belong together for you.",
    ]
    model_of(providers).handlers["reply"] = lambda request: {
        "text": wording.pop(0),
        "about_owner": True,
        "cited": [handle_of(request, NAME)],
        "notes": [],
        "natural_break": False,
    }
    events = say(signed_in, ABOUT_REVIEWS)
    turn = events[-1]["turn"]
    assert turn["text"].startswith("I wonder whether")
    requests = [r for r in model_of(providers).requests if r.purpose == "reply"]
    assert guard.NOT_HEDGED in requests[1].messages[-1].text
    (chip,) = turn["cited"]
    assert (chip["kind"], chip["id"], chip["label"], chip["status"], chip["life_area"]) == (
        "constellation", named["id"], NAME, "hypothesis", "work",
    )  # fmt: skip

    with user_session(account[0]) as session:
        stored = session.scalars(
            select(ConversationTurn).where(ConversationTurn.role == "ljos")
        ).all()
        cited = [Item(CONSTELLATION, uuid.UUID(c["id"])) for turn in stored for c in turn.cited]
        assert cited and guard.still_there(session, cited)
        # One that the map does not gather was never shown and cannot be cited.
        assert not guard.still_there(session, [Item(CONSTELLATION, uuid.uuid4())])
        # Nothing he said was written on the constellation or into its log.
        assert session.scalar(select(Constellation.note)) == NOTE
        assert session.scalar(select(func.count()).select_from(ConstellationEdit)) == 1
        # With its concepts deleted the constellation is gone, and so is the citation.
        session.execute(
            update(Node)
            .where(Node.id.in_([uuid.UUID(i) for i in named["member_ids"]]))
            .values(deleted_at=func.now())
        )
    with user_session(account[0]) as session:
        assert not guard.still_there(session, cited)
    conversations = signed_in.get(f"{API}/conversations").json()
    read = [signed_in.get(f"{API}/conversations/{c['id']}").json() for c in conversations]
    assert [chip for c in read for turn in c["turns"] for chip in turn["cited"]] == []


def test_no_constellation_is_brought_from_a_subject_that_is_off_limits(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    build(signed_in, providers)
    with companion_session(account[0]) as session:
        assert retrieve(session, providers.embedder, ABOUT_REVIEWS).constellations
    with user_session(account[0]) as session:
        topics.say_not_now(session, account[0], "work")
    with companion_session(account[0]) as session:
        assert retrieve(session, providers.embedder, ABOUT_REVIEWS).constellations == []


def test_in_quiet_no_constellation_is_voiced() -> None:
    handles = Handles()
    handle = handles.handle(CONSTELLATION, uuid.uuid4(), "hypothesis")
    reply = {"text": "Perhaps these belong together.", "about_owner": True, "cited": [handle]}
    assert isinstance(guard.check(reply, handles, "an invented message"), guard.Reply)
    assert guard.check(reply, handles, "an invented message", guard.Limits(quiet=True)) == [
        guard.QUIET_HYPOTHESIS
    ]
    plain = {**reply, "text": "These belong together."}
    assert guard.check(plain, handles, "an invented message") == [guard.NOT_HEDGED]
