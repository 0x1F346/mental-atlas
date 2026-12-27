"""Notes on findings, what was missed, and the report of both (D-179). Invented only."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from atlas.companion.session import companion_session
from atlas.db.models import ReviewNote
from atlas.db.session import user_session
from atlas.providers.base import Providers
from tests.conftest import run_pipeline
from tests.test_item_edits import API
from tests.test_review_api import concept, decide, upload


def note(client: TestClient, source_id: str, key: str, words: str) -> Any:
    return client.put(f"{API}/sources/{source_id}/review/notes", json={"key": key, "text": words})


def report(client: TestClient) -> str:
    return str(client.get(f"{API}/review/feedback").json()["markdown"])


def test_a_note_is_kept_on_its_finding_and_decides_nothing(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = upload(signed_in, providers, account[0])
    doc = signed_in.get(f"{API}/sources/{source_id}/review").json()
    dread, edge = concept(doc, "dread"), doc["relationships"][0]
    said = doc["statements"][0]
    after = note(signed_in, source_id, dread["key"], "  Too strong.  ").json()
    assert concept(after, "dread")["note"] == "Too strong."
    assert concept(after, "dread")["decision"] is None and after["decided"] == doc["decided"]
    after = note(signed_in, source_id, edge["key"], "The other way round.").json()
    assert after["relationships"][0]["note"] == "The other way round."
    after = note(signed_in, source_id, said["key"], "I was joking.").json()
    assert after["statements"][0]["note"] == "I was joking."
    assert "words; not decided, or no longer found\n  > I was joking." in report(signed_in)
    # Written again it is replaced, and with no words it goes.
    after = note(signed_in, source_id, dread["key"], "Only a little.").json()
    assert concept(after, "dread")["note"] == "Only a little."
    after = note(signed_in, source_id, dread["key"], " ").json()
    assert concept(after, "dread")["note"] is None
    assert note(signed_in, source_id, "node:nothing", "x").status_code == 404
    assert note(signed_in, source_id, dread["key"], "x" * 1001).status_code == 422


def test_a_note_is_found_again_when_the_source_is_read_anew(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = upload(signed_in, providers, account[0])
    doc = signed_in.get(f"{API}/sources/{source_id}/review").json()
    note(signed_in, source_id, concept(doc, "dread")["key"], "Too strong.")
    again = signed_in.post(f"{API}/sources/{source_id}/reprocess", json={"stage": "statements"})
    assert again.status_code == 200
    run_pipeline(providers)
    fresh = signed_in.get(f"{API}/sources/{source_id}/review").json()
    assert fresh["run_id"] != doc["run_id"]
    assert concept(fresh, "dread")["note"] == "Too strong."


def test_what_was_missed_can_be_said_before_and_after_the_commit(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    source_id = upload(signed_in, providers, account[0])
    url = f"{API}/sources/{source_id}/review/missed"
    assert signed_in.get(url).json() == []
    first = signed_in.post(url, json={"about": "need", "text": " Rest. "}).json()
    assert [(m["about"], m["text"]) for m in first] == [("need", "Rest.")]
    signed_in.post(f"{API}/sources/{source_id}/review/bulk", json={})
    signed_in.post(f"{API}/sources/{source_id}/review/commit")
    run_pipeline(providers)
    second = signed_in.post(url, json={"about": "connection", "text": "Tired, so quiet."}).json()
    assert [m["about"] for m in second] == ["need", "connection"]
    assert signed_in.post(url, json={"about": "planet", "text": "x"}).status_code == 422
    assert signed_in.post(url, json={"about": "need", "text": "  "}).status_code == 422
    left = signed_in.delete(f"{url}/{first[0]['id']}").json()
    assert [m["about"] for m in left] == ["connection"]
    assert signed_in.delete(f"{url}/{first[0]['id']}").status_code == 404


def test_the_report_holds_verdicts_and_notes_and_nothing_of_the_atlas(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    assert "Nothing has been reviewed yet." in report(signed_in)
    source_id = upload(signed_in, providers, account[0])
    doc = signed_in.get(f"{API}/sources/{source_id}/review").json()
    shame = concept(doc, "shame")
    decide(
        signed_in,
        source_id,
        concept(doc, "dread")["key"],
        verdict="rejected",
        reason="over_reach",
    )
    decide(signed_in, source_id, shame["key"], verdict="edited", edited={"name": "old shame"})
    note(signed_in, source_id, shame["key"], "It has an older name.\nI said so twice.")
    signed_in.post(
        f"{API}/sources/{source_id}/review/missed", json={"about": "need", "text": "Rest."}
    )
    signed_in.post(f"{API}/sources/{source_id}/review/bulk", json={})
    signed_in.post(f"{API}/sources/{source_id}/review/commit")
    run_pipeline(providers)

    said = report(signed_in)
    assert "## 1. Therapy session" in said
    assert "- feeling (rune); new; rejected; why: over reach" in said
    assert "- feeling (rune); new; edited; changed: name" in said
    assert "  > It has an older name.\n  > I said so twice." in said
    assert "### Missed\n\n- need\n  > Rest." in said
    assert "Made with: " in said and "not known" not in said
    # Neither what was found, nor what it was changed to, nor a quote, nor a title.
    for held in ("dread", "shame", doc["source"]["title"]):
        assert held not in said.replace("older name", "")
    for quoted in doc["statements"]:
        assert quoted["quote"] not in said


def test_notes_are_the_owners_alone_and_go_with_their_source(
    signed_in: TestClient,
    providers: Providers,
    account: tuple[uuid.UUID, str],
    other_user_id: uuid.UUID,
) -> None:
    source_id = upload(signed_in, providers, account[0])
    signed_in.post(
        f"{API}/sources/{source_id}/review/missed", json={"about": "need", "text": "Rest."}
    )
    with user_session(other_user_id) as session:
        assert session.scalars(select(ReviewNote)).all() == []
    # Ljós has no way to them.
    with pytest.raises(DBAPIError), companion_session(account[0]) as session:
        session.execute(text("SELECT text FROM review_notes"))
    assert signed_in.delete(f"{API}/sources/{source_id}").status_code in (200, 204)
    run_pipeline(providers)
    with user_session(account[0]) as session:
        assert session.scalars(select(ReviewNote)).all() == []
