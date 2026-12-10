"""Curated exports (M19-T3). Invented data only."""

import io
import json
import uuid
import zipfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from atlas.db.models import Base, Export, Journey, JourneyEntry
from atlas.db.session import user_session
from atlas.export import archive, profiles, restore
from atlas.export.errors import Refused
from atlas.journeys import library as journeys
from atlas.providers.base import Providers
from tests.conftest import make_user, run_pipeline
from tests.export_support import blobs_of, fill_every_table
from tests.support import Builder, build_first_session

API = "/api/v1"


def curated(
    session: Session, tmp_path: Path, profile: str, **options: bool
) -> tuple[dict[str, Any], str, bytes]:
    """Write a curated export: its document, its Markdown, and every byte it holds."""
    path = tmp_path / f"{uuid.uuid4().hex}.zip"
    profiles.write(session, profile, options, path)
    with zipfile.ZipFile(path) as opened:
        assert sorted(opened.namelist()) == ["manifest.json", "profile.json", "profile.md"]
        everything = b"\n".join(opened.read(name) for name in opened.namelist())
        return (
            json.loads(opened.read(profiles.PROFILE_JSON)),
            opened.read(profiles.PROFILE_MD).decode(),
            everything,
        )


def names(document: dict[str, Any]) -> set[str]:
    return {concept["name"] for concept in document["concepts"]}


def test_a_profile_holds_its_kinds_of_concept_with_no_quotes_and_no_people(
    db: Session, user_id: uuid.UUID, tmp_path: Path
) -> None:
    build_first_session(Builder(db, user_id))
    document, markdown, everything = curated(db, tmp_path, "inner_workings")

    assert names(document) == {"dread", "I will be found out", "going quiet"}
    assert document["options"] == {
        "include_quotes": False, "include_people": False, "include_journeys": False,
    }  # fmt: skip
    assert all("quotes" not in concept for concept in document["concepts"])
    # No quote and nobody else, anywhere in the file.
    assert b"Dana" not in everything
    assert b"I felt dread" not in everything
    assert "No quotes. No other people." in markdown
    # Each connection is between two things that are both in the profile.
    kept = {concept["id"] for concept in document["concepts"]}
    assert document["relationships"]
    assert all(link["from"] in kept and link["to"] in kept for link in document["relationships"])


def test_every_item_says_how_it_is_known(db: Session, user_id: uuid.UUID, tmp_path: Path) -> None:
    """A hypothesis always carries its label (rule 11), in the data and in the text."""
    build_first_session(Builder(db, user_id))
    document, markdown, _ = curated(db, tmp_path, "inner_workings")
    status = {concept["name"]: concept["status"] for concept in document["concepts"]}
    assert set(status.values()) <= {"stated", "observed", "hypothesis"}
    for name, known in status.items():
        assert f"**{name}** ({known}" in markdown
    assert "hypothesis: a guess the AI drew; nobody has said it" in markdown
    assert all(link["status"] for link in document["relationships"])


def test_the_whole_map_leaves_out_people_and_what_names_them(
    db: Session, user_id: uuid.UUID, tmp_path: Path
) -> None:
    build_first_session(Builder(db, user_id))
    document, _, everything = curated(db, tmp_path, "whole_map")
    # The person is gone, and so is the event that carries her name.
    assert names(document) == {"dread", "I will be found out", "going quiet"}
    assert b"Dana" not in everything and "Me" not in names(document)
    assert document["left_out"] == {
        "people": 1, "concepts_naming_people": 1, "from_journeys": 0,
    }  # fmt: skip


def test_people_are_in_it_only_when_the_owner_chooses(
    db: Session, user_id: uuid.UUID, tmp_path: Path
) -> None:
    build_first_session(Builder(db, user_id))
    document, markdown, _ = curated(db, tmp_path, "whole_map", include_people=True)
    assert {"Dana", "Review with Dana, January 2026"} <= names(document)
    # The owner's own node is not a concept of theirs.
    assert "Me" not in names(document)
    assert document["left_out"] == {"from_journeys": 0}
    assert "With other people." in markdown
    # A profile that has no people in it does not gain them.
    inner, _, _ = curated(db, tmp_path, "inner_workings", include_people=True)
    assert "Dana" not in names(inner)


def test_quotes_are_in_it_only_when_the_owner_chooses_and_still_name_nobody(
    db: Session, user_id: uuid.UUID, tmp_path: Path
) -> None:
    build_first_session(Builder(db, user_id))
    document, markdown, everything = curated(db, tmp_path, "inner_workings", include_quotes=True)
    quotes = [quote for concept in document["concepts"] for quote in concept["quotes"]]
    assert quotes and all(quote["said_by"] in {"self", "therapist"} for quote in quotes)
    assert "> “" in markdown and "With quotes. No other people." in markdown
    # A quote that names someone stays out while people do.
    assert b"Dana" not in everything
    assert document["left_out"]["quotes_naming_people"] >= 1

    both, _, with_people = curated(
        db, tmp_path, "inner_workings", include_quotes=True, include_people=True
    )
    assert b"I felt dread before the review with Dana." in with_people
    assert "quotes_naming_people" not in both["left_out"]


def test_a_name_is_matched_as_a_word_whatever_its_case(
    db: Session, user_id: uuid.UUID, tmp_path: Path
) -> None:
    builder = Builder(db, user_id)
    s = builder.source("Invented", build_first_session(builder).source.occurred_at)
    said = s.say("self", "I keep an invented diary about danazol and about DANA.")
    s.link(said, s.node("belief", "DANA will judge me"))
    s.link(said, s.node("behaviour", "reading about danazol"))
    document, _, _ = curated(db, tmp_path, "inner_workings")
    assert "reading about danazol" in names(document)
    assert "DANA will judge me" not in names(document)


def test_a_curated_export_reads_only_the_atlas() -> None:
    """Journeys, medication and every table still to come are out until a profile is
    written to choose them: this module reads six tables and no others."""
    read = {
        value.__tablename__
        for value in vars(profiles).values()
        if isinstance(value, type) and issubclass(value, Base) and hasattr(value, "__tablename__")
    }
    assert read == profiles.READS == {
        "nodes", "node_aliases", "edges", "evidence", "statements", "life_areas", "sources",
    }  # fmt: skip
    assert profiles.JOURNEY_MARK == journeys.MARK


def test_what_is_known_only_from_a_journey_is_left_out_by_default(
    db: Session, user_id: uuid.UUID, tmp_path: Path
) -> None:
    """Plan v2 section 9.8: "Journey records are left out of every curated export by
    default." The journey tables are never read; what the atlas learned from the notes
    around one is left out too, unless something else also says it."""
    builder = Builder(db, user_id)
    first = build_first_session(builder)
    journey = Journey(user_id=user_id, title="An invented weekend", checklist=[])
    db.add(journey)
    db.flush()
    note = builder.source("Journey note", first.source.occurred_at)
    journeys.mark(note.source)
    db.add(
        JourneyEntry(
            user_id=user_id, journey_id=journey.id, phase="integration", source_id=note.source.id
        )
    )
    said = note.say("self", "An invented line about the sea opening up.")
    only = note.node("feeling", "awe at the sea")
    note.link(said, only)
    # Something an ordinary session also says: it stays, without the journey's quote.
    shared = note.node("feeling", "an invented shared feeling")
    note.link(said, shared)
    elsewhere = first.say("self", "An invented line said in an ordinary session.")
    first.link(elsewhere, shared)
    db.flush()

    for include_quotes in (False, True):
        document, markdown, everything = curated(
            db, tmp_path, "whole_map", include_quotes=include_quotes, include_people=True
        )
        assert "awe at the sea" not in names(document)
        assert "an invented shared feeling" in names(document)
        text = everything.decode()
        assert "sea opening up" not in text and "An invented weekend" not in text
        assert document["left_out"]["from_journeys"] == 1
        assert "Nothing known only from a journey." in markdown
    assert "An invented line said in an ordinary session." in text

    # Removing the journey's own record does not let its notes into an export.
    db.delete(journey)
    db.flush()
    document, _, _ = curated(db, tmp_path, "whole_map", include_quotes=True)
    assert "awe at the sea" not in names(document)

    # Only by the owner's choice.
    chosen, _, everything = curated(
        db, tmp_path, "whole_map", include_quotes=True, include_journeys=True
    )
    assert "awe at the sea" in names(chosen) and "sea opening up" in everything.decode()


def test_nothing_else_in_the_space_is_in_a_curated_export(
    user_id: uuid.UUID, providers: Providers, tmp_path: Path
) -> None:
    fill_every_table(user_id, providers)
    with user_session(user_id) as session:
        for include in (False, True):
            _, _, everything = curated(
                session, tmp_path, "whole_map", include_quotes=include, include_people=include
            )
            text = everything.decode()
            for elsewhere in (
                "An invented thing the owner said.",  # a conversation
                "An invented reply.",  # Ljós
                "An invented note.",  # what he noticed
                "an invented walk",  # the bad-day plan
                "An invented page",  # the journal
                "rested",  # a check-in
                "@example.com",  # the account
                str(user_id),
            ):
                assert elsewhere not in text, elsewhere


def test_a_curated_export_is_asked_for_written_and_logged(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    with user_session(account[0]) as session:
        build_first_session(Builder(session, account[0]))

    offered = signed_in.get(f"{API}/export-profiles").json()
    assert [profile["key"] for profile in offered] == list(profiles.PROFILES)
    assert all(profile["name"] and profile["about"] for profile in offered)

    asked = signed_in.post(
        f"{API}/exports",
        json={"kind": "curated", "profile": "values_needs_traits", "include_quotes": True},
    )
    assert asked.status_code == 202
    body = asked.json()
    assert (body["kind"], body["profile"], body["profile_name"]) == (
        "curated", "values_needs_traits", "Values, needs and traits",
    )  # fmt: skip
    assert (body["include_quotes"], body["include_people"]) == (True, False)
    # The same profile again waits; another profile, or the full export, does not.
    again = signed_in.post(
        f"{API}/exports", json={"kind": "curated", "profile": "values_needs_traits"}
    )
    assert (again.status_code, again.json()["error"]["code"]) == (409, "export_in_progress")
    assert (
        signed_in.post(
            f"{API}/exports", json={"kind": "curated", "profile": "whole_map"}
        ).status_code
        == 202
    )
    full = signed_in.post(f"{API}/exports", json={"kind": "full"}).json()

    run_pipeline(providers)
    done = signed_in.get(f"{API}/exports/{body['id']}").json()
    assert (done["status"], done["has_file"]) == ("done", True)
    key = done["download_url"].removeprefix("memory://download/").split("?")[0]
    assert "/mental-atlas-values_needs_traits-" in key
    opened = zipfile.ZipFile(io.BytesIO(blobs_of(providers).objects[key][0]))
    manifest = json.loads(opened.read(archive.MANIFEST))
    assert (manifest["kind"], manifest["profile"]) == ("curated", "values_needs_traits")
    assert manifest["options"] == {
        "include_quotes": True, "include_people": False, "include_journeys": False,
    }  # fmt: skip

    # Every export is logged, with what it was and what was chosen. Counts only.
    with user_session(account[0]) as session:
        logged = session.get(Export, uuid.UUID(body["id"]))
        assert logged is not None
        assert (logged.kind, logged.profile) == ("curated", "values_needs_traits")
        assert logged.options == {"include_quotes": True, "include_people": False}
        assert set(logged.counts) == {"concepts", "relationships", "quotes", "left_out"}
    listed = signed_in.get(f"{API}/exports").json()
    assert {(row["kind"], row["profile"]) for row in listed} == {
        ("full", None), ("curated", "values_needs_traits"), ("curated", "whole_map"),
    }  # fmt: skip
    # A curated export does not take the place of the full one, nor the other way round.
    assert all(row["has_file"] for row in listed)
    assert signed_in.get(f"{API}/exports/{full['id']}").json()["status"] == "done"


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"kind": "curated"}, 422),
        ({"kind": "curated", "profile": "everything_about_dana"}, 422),
        ({"kind": "full", "profile": "whole_map"}, 422),
        ({"kind": "full", "include_quotes": True}, 422),
        ({"kind": "everything"}, 422),
    ],
)
def test_an_export_that_makes_no_sense_is_refused(
    body: dict[str, Any], status: int, signed_in: TestClient
) -> None:
    assert signed_in.post(f"{API}/exports", json=body).status_code == status
    assert signed_in.get(f"{API}/exports").json() == []


def test_a_curated_export_cannot_be_restored(
    db: Session, user_id: uuid.UUID, providers: Providers, tmp_path: Path
) -> None:
    build_first_session(Builder(db, user_id))
    path = tmp_path / "curated.zip"
    profiles.write(db, "whole_map", {}, path)
    target = make_user()
    with pytest.raises(Refused) as refused, user_session(target) as session:
        restore.restore(session, target, path, providers.blobs, tmp_path)
    assert refused.value.code == "archive_not_full"
