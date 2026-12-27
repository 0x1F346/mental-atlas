"""Chapters of the owner's life (D-121): where a concept is placed and why. Invented only."""

import datetime
import json
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.db.models import ItemEdit
from atlas.db.session import user_session
from atlas.domain.chapters import (
    Chapter,
    ChapterSettings,
    attribute_period,
    carries_on,
    in_words,
    lasting,
    of_link,
    period,
)
from atlas.graph.chapters import Placing, Told, place_edge
from atlas.graph.store import GraphEdge
from atlas.pipeline.test_data import BlobError, parse_test_data
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.test_item_edits import done
from tests.test_test_data import landmarks, upload

API = "/api/v1"
C, T, A = Chapter
BORN = ChapterSettings(birth_year=1988)


def day(year: int) -> datetime.date:
    return datetime.date(year, 6, 1)


# --- The rules, with no database -----------------------------------------------------


def test_a_day_is_placed_by_the_year_of_birth() -> None:
    assert [BORN.chapter_of(day(y)) for y in (1987, 1988, 2000, 2001, 2005, 2006, 2026)] == [
        None, C, C, T, T, A, A,
    ]  # fmt: skip
    # Without a year of birth no date can be placed, and none is guessed.
    assert ChapterSettings().chapter_of(day(1995)) is None
    assert ChapterSettings().spanned((day(1995), day(2020))) == set()


def test_a_period_is_in_every_chapter_it_touches() -> None:
    assert BORN.of_periods([(day(1999), day(2002))]) == [C, T]
    assert BORN.of_periods([(day(1990), day(2020))]) == [C, T, A]
    assert BORN.of_periods([(day(1960), day(1990))]) == [C]  # From the birth on.
    assert BORN.of_periods([(day(1950), day(1960))]) == []
    # One known end is not stretched to the other.
    assert period(day(1995), None) == (day(1995), day(1995))
    assert period(None, None) is None


def test_an_events_and_a_situations_own_dates_place_them() -> None:
    def chapters(node_type: str, **attributes: object) -> list[Chapter]:
        own = attribute_period(node_type, attributes)
        return BORN.of_periods([own]) if own else []

    assert chapters("event", when="1995-04-01", precision="year") == [C]
    assert chapters("event", when="not a date") == [] and chapters("event") == []
    assert chapters("situation", start="1999-01-01", end="2003-01-01") == [C, T]
    # One still going on is in every chapter since it began; one that is not said to be is not.
    assert chapters("situation", start="1999-01-01", time_status="current") == [C, T, A]
    assert chapters("situation", start="1999-01-01") == [C]
    assert chapters("person", when="1995-04-01") == []


def test_the_owner_can_move_where_a_chapter_starts() -> None:
    early = ChapterSettings(1988, adolescence_from=11, adulthood_from=21)
    assert early.chapter_of(day(1999)) is T and BORN.chapter_of(day(1999)) is C
    assert early.chapter_of(day(2008)) is T and BORN.chapter_of(day(2008)) is A


@pytest.mark.parametrize(
    ("words", "chapters"),
    [
        ("when I was about seven", [C]),
        ("I was 7 or 8", [C]),
        ("at the age of 14", [T]),
        ("when I was twenty-five", [A]),
        ("between the ages of 6 and 15", [C, T]),
        ("16 years old", [T]),
        ("as a little girl", [C]),
        ("When I was a kid", [C]),
        ("growing up", [C, T]),
        ("back in high school", [T]),
        ("in my early 30s", [A]),
        ("in my late twenties", [A]),
        ("my whole life", [C, T, A]),
        ("ever since I was a kid", [C, T, A]),
        ("since high school", [T, A]),
        # Said too loosely to place, or not about the owner's age at all.
        ("when I was young", []),
        ("back then", []),
        ("at school", []),
        ("last Tuesday", []),
        ("after high school", []),
        ("before I went to university", []),
        ("his childhood", []),
        ("my father's childhood", []),
        ("when my dad was seven", []),
        ("I was ten minutes late", []),
        ("I was two years into it", []),
        ("when I was one of five", []),
        ("", []),
        (None, []),
    ],
)
def test_only_words_that_name_a_time_of_life_are_read(
    words: str | None, chapters: list[Chapter]
) -> None:
    assert in_words(words, ChapterSettings()) == chapters


def test_a_relationship_is_shown_where_both_its_ends_are() -> None:
    assert of_link([C, T, A], [C], []) == [C]
    assert of_link([C, T, A], [C, A], []) == [C, A]
    assert of_link([C, T, A], [C, A], [C]) == [C]  # Its own dates narrow it.
    assert of_link([C, A], [C, A], [T]) == [C, A]  # A date where neither end is does not.
    assert of_link([C], [A], []) == []  # It crosses between chapters.
    assert of_link([C], None, []) == [C]  # An end with no time yet follows the other.
    assert of_link(None, None, [T]) == [T]
    assert of_link(None, None, []) == []


def test_a_relationship_that_never_ended_is_still_here() -> None:
    everywhere = Placing([C, T, A], "owner")

    def shown(start: int | None, end: int | None) -> list[Chapter]:
        edge = GraphEdge(
            id=uuid.uuid4(),
            type="ABOUT",
            from_id=uuid.uuid4(),
            to_id=uuid.uuid4(),
            context_event_id=None,
            attributes={},
            status="stated",
            noticed_by=("self",),
            evidence_count=1,
            first_seen_at=None,
            last_seen_at=None,
            valid_from=day(start) if start else None,
            valid_to=day(end) if end else None,
        )
        return place_edge(edge, [], (everywhere, everywhere), BORN)

    assert shown(1998, None) == [C, T, A]
    assert shown(2003, None) == [T, A]
    assert shown(None, 2003) == [C, T]  # Nobody said when it began, only that it ended.
    assert shown(1998, 1999) == [C]
    assert shown(None, None) == [C, T, A]
    assert lasting(None, None) is None


def test_what_has_gone_on_since_a_day_is_in_every_chapter_after_it() -> None:
    assert Told(day(1997), None, "ever since 1997").chapters(BORN) == [C, T, A]
    assert Told(day(1997), None, "ever since I was nine").chapters(BORN) == [C, T, A]
    assert Told(day(1997), None, "in 1997").chapters(BORN) == [C]
    assert Told(day(1997), day(1998), "since then, for a year").chapters(BORN) == [C]
    # Without a year of birth only the words can say it.
    assert Told(day(1997), None, "ever since I was nine").chapters(ChapterSettings()) == [C, T, A]
    assert Told(day(1997), None, "ever since 1997").chapters(ChapterSettings()) == []
    assert not carries_on(None) and not carries_on("sincerely")


def test_test_data_says_what_time_it_is_about() -> None:
    blob = {"person": [{"name": "Mum", "about": [1994, "2003-02", "2001/2006", "as a child"]}]}
    about = parse_test_data(blob).person[0].about
    assert [(a.start, a.end) for a in about[:3]] == [
        (datetime.date(1994, 1, 1), datetime.date(1994, 12, 31)),
        (datetime.date(2003, 2, 1), datetime.date(2003, 2, 28)),
        (datetime.date(2001, 1, 1), datetime.date(2006, 12, 31)),
    ]
    assert about[3].words == "as a child" and about[3].start is None
    for wrong in ("1994-13", "1994-02-31", ["x" * 300], 7.5):
        with pytest.raises(BlobError):
            parse_test_data({"person": [{"name": "Mum", "about": wrong}]})


# --- On the map ------------------------------------------------------------------------

STORY: dict[str, Any] = {
    "person": [
        {"name": "Mum", "life_area": "family", "about": ["1994", "2003", "2024"]},
        {"name": "Steve", "life_area": "friendships", "about": ["1996/1998"]},
        {"name": "Priya", "life_area": "work"},
    ],
    "event": [
        {"name": "the kitchen argument", "when": "1995-04-01"},
        {"name": "the promotion", "when": "2021-03-01"},
    ],
    "feeling": [
        {"name": "dread", "about": ["when I was seven", "2024"]},
        {"name": "pride", "contradicted": 1},
    ],
    "relationships": [
        {"type": "INVOLVES", "from": "the kitchen argument", "to": "Mum"},
        {"type": "ABOUT", "from": "dread", "to": "Mum", "about": ["1995"]},
        {"type": "ABOUT", "from": "pride", "to": "Priya"},
        {"type": "INVOLVES", "from": "the promotion", "to": "Steve"},
    ],
}


def born(client: TestClient, year: int | None = 1988, **ages: int) -> None:
    response = client.put(f"{API}/chapters", json={"birth_year": year, **ages})
    assert response.status_code == 200, response.json()


def told(client: TestClient, providers: Providers, story: dict[str, Any] = STORY) -> None:
    upload(client, story)
    run_pipeline(providers)


def link(client: TestClient, one: str, other: str) -> dict[str, Any]:
    marks = landmarks(client)
    ends = {marks[one]["id"], marks[other]["id"]}
    links = client.get(f"{API}/map").json()["links"]
    found: dict[str, Any] = next(x for x in links if {x["from_id"], x["to_id"]} == ends)
    return found


def test_the_map_says_which_chapters_each_rune_is_in(
    signed_in: TestClient, providers: Providers
) -> None:
    told(signed_in, providers)
    # Before the owner gives a year of birth, only the words place anything.
    marks = landmarks(signed_in)
    assert (marks["Mum"]["chapters"], marks["Mum"]["placed_by"]) == ([], "none")
    assert marks["dread"]["chapters"] == ["childhood"]

    born(signed_in)
    marks = landmarks(signed_in)
    assert marks["Mum"]["chapters"] == ["childhood", "adolescence", "adulthood"]
    assert marks["Steve"]["chapters"] == ["childhood"]
    assert marks["the kitchen argument"]["chapters"] == ["childhood"]
    assert marks["the promotion"]["chapters"] == ["adulthood"]
    assert (marks["dread"]["chapters"], marks["dread"]["placed_by"]) == (
        ["childhood", "adulthood"],
        "said",
    )
    # Nothing was said about when, so nothing is claimed.
    assert (marks["Priya"]["chapters"], marks["Priya"]["placed_by"]) == ([], "none")
    # The owner is in every chapter of their own life.
    assert marks["Me"]["chapters"] == ["childhood", "adolescence", "adulthood"]
    # Placing a rune never moves it.
    assert {n: (m["x"], m["y"]) for n, m in marks.items()} == {
        n: (m["x"], m["y"]) for n, m in landmarks(signed_in).items()
    }


def test_links_belong_to_chapters_and_can_cross_them(
    signed_in: TestClient, providers: Providers
) -> None:
    told(signed_in, providers)
    born(signed_in)
    # Mum is in all three and dread in two, but what joins them was said of 1995.
    assert link(signed_in, "dread", "Mum")["chapters"] == ["childhood"]
    assert link(signed_in, "the kitchen argument", "Mum")["chapters"] == ["childhood"]
    crossing = link(signed_in, "the promotion", "Steve")
    assert crossing["crosses"] and crossing["chapters"] == []
    assert not link(signed_in, "pride", "Priya")["crosses"]  # Neither has a time.

    promotion = landmarks(signed_in)["the promotion"]["id"]
    detail = signed_in.get(f"{API}/nodes/{promotion}").json()
    assert (detail["chapters"], detail["placed_by"]) == (["adulthood"], "said")
    [relationship] = detail["relationships"]
    assert relationship["crosses"] and relationship["other_chapters"] == ["childhood"]


def test_the_evidence_shows_what_placed_it(signed_in: TestClient, providers: Providers) -> None:
    told(signed_in, providers)
    born(signed_in)
    dread = landmarks(signed_in)["dread"]["id"]
    items = signed_in.get(f"{API}/nodes/{dread}/evidence").json()["items"]
    assert [(i["about_time_text"], i["about_from"], i["chapters"]) for i in items] == [
        ("when I was seven", None, ["childhood"]),
        (None, "2024-01-01", ["adulthood"]),
    ]


def test_the_owners_word_wins_and_can_be_taken_back(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    told(signed_in, providers)
    born(signed_in)
    mum = landmarks(signed_in)["Mum"]["id"]

    def say(chapters: list[str]) -> dict[str, Any]:
        done(
            signed_in,
            providers,
            signed_in.patch(f"{API}/nodes/{mum}", json={"changes": {"chapters": chapters}}),
        )
        return landmarks(signed_in)["Mum"]

    placed = say(["adulthood", "childhood"])
    assert (placed["chapters"], placed["placed_by"]) == (["childhood", "adulthood"], "owner")
    history = signed_in.get(f"{API}/nodes/{mum}/history").json()
    assert history[0]["before"]["chapters"] == []
    assert history[0]["after"]["chapters"] == ["childhood", "adulthood"]
    # Another edit leaves them alone.
    done(
        signed_in,
        providers,
        signed_in.patch(f"{API}/nodes/{mum}", json={"changes": {"description": "x"}}),
    )
    assert landmarks(signed_in)["Mum"]["placed_by"] == "owner"
    back = say([])
    assert (len(back["chapters"]), back["placed_by"]) == (3, "said")
    with user_session(account[0]) as session:
        edits = session.scalars(select(ItemEdit).where(ItemEdit.target_id == uuid.UUID(mum))).all()
        assert len(edits) == 3  # Every one is logged (rule 20).


def test_a_merge_keeps_the_chapters_of_both(signed_in: TestClient, providers: Providers) -> None:
    told(signed_in, providers, {"person": [{"name": "Mum", "about": ["2024"]}, "Mother", "Ana"]})
    born(signed_in)
    marks = landmarks(signed_in)
    done(
        signed_in,
        providers,
        signed_in.patch(
            f"{API}/nodes/{marks['Mother']['id']}", json={"changes": {"chapters": ["childhood"]}}
        ),
    )
    into = {"into": marks["Mum"]["id"]}
    done(
        signed_in,
        providers,
        signed_in.post(f"{API}/nodes/{marks['Mother']['id']}/merge", json=into),
    )
    mum = landmarks(signed_in)["Mum"]
    assert (mum["chapters"], mum["placed_by"]) == (["childhood", "adulthood"], "owner")
    # Two that say nothing of their own leave it to what was said.
    done(signed_in, providers, signed_in.post(f"{API}/nodes/{marks['Ana']['id']}/merge", json=into))
    # She is shown by her own name now that it is known (D-166).
    merged = landmarks(signed_in)["Ana"]
    assert (merged["id"], merged["chapters"]) == (mum["id"], ["childhood", "adulthood"])


def test_what_is_refused(signed_in: TestClient, providers: Providers) -> None:
    told(signed_in, providers)
    marks = landmarks(signed_in)
    for changes, code in (({"chapters": ["old age"]}, "unknown_chapter"), ({"chapters": "x"}, "unknown_chapter")):  # fmt: skip
        refused = signed_in.patch(f"{API}/nodes/{marks['Mum']['id']}", json={"changes": changes})
        assert (refused.status_code, refused.json()["error"]["code"]) == (422, code)
    me = signed_in.patch(
        f"{API}/nodes/{marks['Me']['id']}", json={"changes": {"chapters": ["childhood"]}}
    )
    assert (me.status_code, me.json()["error"]["code"]) == (422, "system_node")
    # The therapist is made by the system too, but was met at some time in the owner's life.
    therapist = next(m for m in marks.values() if m["name"] not in {"Me"} and m["type"] == "person"
                     and m["evidence_count"] == 0)  # fmt: skip
    done(
        signed_in,
        providers,
        signed_in.patch(
            f"{API}/nodes/{therapist['id']}", json={"changes": {"chapters": ["adulthood"]}}
        ),
    )


def test_when_the_chapters_were_is_the_owners_to_set(signed_in: TestClient) -> None:
    nothing = {"birth_year": None, "adolescence_from": 13, "adulthood_from": 18}
    assert signed_in.get(f"{API}/chapters").json() == nothing
    born(signed_in, 1988, adolescence_from=12, adulthood_from=21)
    saved = {"birth_year": 1988, "adolescence_from": 12, "adulthood_from": 21}
    assert signed_in.get(f"{API}/chapters").json() == saved
    assert signed_in.get(f"{API}/map").json()["chapters"] == saved
    # The other settings are untouched by it.
    assert signed_in.get(f"{API}/settings").status_code == 200
    next_year = datetime.datetime.now(datetime.UTC).year + 1
    for wrong, code in (
        ({"birth_year": 1850}, "birth_year_out_of_range"),
        ({"birth_year": next_year}, "birth_year_out_of_range"),
        ({"birth_year": 1988, "adolescence_from": 18}, "chapters_out_of_order"),
    ):
        refused = signed_in.put(f"{API}/chapters", json=wrong)
        assert (refused.status_code, refused.json()["error"]["code"]) == (422, code)
    assert signed_in.put(f"{API}/chapters", json={}).status_code == 422
    assert signed_in.get(f"{API}/chapters").json() == saved
    born(signed_in, None)
    assert signed_in.get(f"{API}/chapters").json() == nothing


def test_a_deleted_quote_no_longer_places_anything(
    signed_in: TestClient, providers: Providers
) -> None:
    """Rule 19: a deleted statement is gone from here as well."""
    told(signed_in, providers)
    born(signed_in)
    dread = landmarks(signed_in)["dread"]
    items = signed_in.get(f"{API}/nodes/{dread['id']}/evidence").json()["items"]
    done(signed_in, providers, signed_in.delete(f"{API}/statements/{items[0]['statement_id']}"))
    assert landmarks(signed_in)["dread"]["chapters"] == ["adulthood"]


def test_said_against_does_not_place(signed_in: TestClient, providers: Providers) -> None:
    told(signed_in, providers, {"feeling": [{"name": "fear", "about": ["2024"]}, "calm"]})
    born(signed_in)
    marks = landmarks(signed_in)
    items = signed_in.get(f"{API}/nodes/{marks['fear']['id']}/evidence").json()["items"]
    done(
        signed_in,
        providers,
        signed_in.patch(f"{API}/evidence/{items[0]['id']}", json={"changes": {"stance": "contradicts"}}),
    )  # fmt: skip
    assert landmarks(signed_in)["fear"]["placed_by"] == "none"


def test_another_owner_sees_none_of_it(
    signed_in: TestClient, providers: Providers, other_user_id: uuid.UUID
) -> None:
    from atlas.graph.chapters import chapter_settings, told_times

    told(signed_in, providers)
    born(signed_in)
    with user_session(other_user_id) as session:
        assert chapter_settings(session) == ChapterSettings()
        assert told_times(session) == {}


def test_the_phrase_of_time_is_never_logged(
    signed_in: TestClient, providers: Providers, capsys: pytest.CaptureFixture[str]
) -> None:
    told(signed_in, providers)
    born(signed_in)
    signed_in.get(f"{API}/map")
    out = capsys.readouterr()
    assert "when I was seven" not in out.out + out.err
    assert "1988" not in json.dumps([out.out, out.err])
