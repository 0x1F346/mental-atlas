"""Asking Ljós about something from its card in the atlas (D-149). Invented data only."""

import re
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from atlas.companion import context, topics
from atlas.db.models import Edge, Evidence, Node, Statement
from atlas.db.session import user_session
from atlas.providers.base import ConversationRequest, Providers
from tests.test_atlas_views import build
from tests.test_derived_retrieval import API, PATTERN, answer, model_of, replies, shown

type Account = tuple[uuid.UUID, str]
# Shares no word with the atlas, so only the subject can bring anything in.
QUESTION = "zzz qqq?"


def ask(client: TestClient, kind: str, item_id: object) -> str:
    conversation = client.post(f"{API}/conversations", json={}).json()["id"]
    sent = client.post(
        f"{API}/conversations/{conversation}/turns",
        json={"text": QUESTION, "about": {"kind": kind, "id": str(item_id)}},
    )
    assert sent.status_code == 200, sent.text
    return sent.text


def found_in(request: ConversationRequest) -> str:
    """The part of the context that was found for this message."""
    return next(
        block.text for block in request.system if block.text.startswith("Found for this message")
    )


def node(user_id: uuid.UUID, name: str) -> uuid.UUID:
    with user_session(user_id) as session:
        return session.scalars(select(Node.id).where(Node.name == name)).one()


def test_a_rune_asked_about_comes_first_and_can_be_cited(
    signed_in: TestClient, account: Account, providers: Providers
) -> None:
    build(signed_in, providers)

    def reply(request: ConversationRequest) -> dict[str, Any]:
        handle = re.search(r"\[(N\d+)\] dread \(", found_in(request))
        assert handle is not None
        return answer("You said you felt dread before the review.", [handle.group(1)])

    model_of(providers).handlers["reply"] = reply
    stream = ask(signed_in, "node", node(account[0], "dread"))
    [request] = replies(providers)
    assert '"dread" in their atlas and is asking about it' in shown(request)
    assert found_in(request).splitlines()[1].split("] ")[1].startswith("dread (feeling")
    # What he said of it is a claim like any other, and it carries its citation.
    assert '"label":"dread"' in stream


def test_a_connection_a_pattern_and_a_constellation_can_be_asked_about(
    signed_in: TestClient, account: Account, providers: Providers
) -> None:
    build(signed_in, providers)
    with user_session(account[0]) as session:
        edge = session.scalars(select(Edge).where(Edge.type == "LED_TO")).first()
        assert edge is not None
        edge_id = edge.id
    doc = signed_in.get(f"{API}/map").json()
    route = next(r for r in doc["routes"] if r["name"] == PATTERN)
    group = doc["constellations"][0]
    model_of(providers).handlers["reply"] = lambda request: "I am here."
    for kind, item_id in (
        ("edge", edge_id),
        ("derived", route["id"]),
        ("constellation", group["id"]),
    ):
        ask(signed_in, kind, item_id)
    edge_asked, pattern_asked, group_asked = replies(providers)
    assert re.search(r"\[R\d+\] .+ LED_TO ", found_in(edge_asked))
    assert re.search(r"\[S\d+\] you said", found_in(edge_asked))
    assert f"[D1] pattern (hypothesis: nobody has said this directly): {PATTERN}" in found_in(
        pattern_asked
    )
    assert f'[K1] "{group["name"]}"' in found_in(group_asked)


def test_what_was_asked_about_is_written_before_the_room_runs_out(
    signed_in: TestClient, providers: Providers, monkeypatch: pytest.MonkeyPatch
) -> None:
    build(signed_in, providers)
    # Room for little more than one thing, as in a full atlas.
    monkeypatch.setattr(context, "ATLAS_BUDGET", 300)
    group = signed_in.get(f"{API}/map").json()["constellations"][0]
    model_of(providers).handlers["reply"] = lambda request: "I am here."
    ask(signed_in, "constellation", group["id"])
    [request] = replies(providers)
    assert f'[K1] "{group["name"]}"' in found_in(request).splitlines()[2]


@pytest.mark.parametrize("kind", ["node", "edge", "derived", "constellation", "statement"])
def test_what_is_not_in_the_atlas_is_passed_over(
    signed_in: TestClient, providers: Providers, kind: str
) -> None:
    build(signed_in, providers)
    model_of(providers).handlers["reply"] = lambda request: "I am here."
    ask(signed_in, kind, uuid.uuid4())
    [request] = replies(providers)
    assert "is asking about it" not in shown(request)


def test_a_deleted_rune_is_not_named(
    signed_in: TestClient, account: Account, providers: Providers
) -> None:
    build(signed_in, providers)
    dread = node(account[0], "dread")
    with user_session(account[0]) as session:
        session.get_one(Node, dread).deleted_at = func.now()
    model_of(providers).handlers["reply"] = lambda request: "I am here."
    ask(signed_in, "node", dread)
    [request] = replies(providers)
    assert "is asking about it" not in shown(request)


def test_the_owner_may_ask_about_what_he_may_not_raise(
    signed_in: TestClient, account: Account, providers: Providers
) -> None:
    build(signed_in, providers)
    dread = node(account[0], "dread")
    with user_session(account[0]) as session:
        topics.set_preference(session, account[0], topics.NODE, str(dread), topics.NOT_NOW)
    model_of(providers).handlers["reply"] = lambda request: "I am here."
    ask(signed_in, "node", dread)
    [request] = replies(providers)
    assert "] dread (feeling" in found_in(request)


def test_the_subject_is_for_one_reply_and_an_unknown_kind_is_refused(
    signed_in: TestClient, account: Account, providers: Providers
) -> None:
    build(signed_in, providers)
    model_of(providers).handlers["reply"] = lambda request: "I am here."
    conversation = signed_in.post(f"{API}/conversations", json={}).json()["id"]
    path = f"{API}/conversations/{conversation}/turns"
    about = {"kind": "node", "id": str(node(account[0], "dread"))}
    signed_in.post(path, json={"text": QUESTION, "about": about})
    signed_in.post(path, json={"text": QUESTION})
    first, second = replies(providers)
    assert "is asking about it" in shown(first) and "is asking about it" not in shown(second)
    refused = signed_in.post(path, json={"text": QUESTION, "about": {**about, "kind": "source"}})
    assert refused.status_code == 422


def test_a_quote_asked_about_comes_first_with_what_it_is_about(
    signed_in: TestClient, account: Account, providers: Providers
) -> None:
    build(signed_in, providers)
    dread = node(account[0], "dread")
    with user_session(account[0]) as session:
        said = session.scalars(
            select(Statement)
            .join(Evidence, Evidence.statement_id == Statement.id)
            .where(Evidence.target_kind == "node", Evidence.target_id == dread)
            .order_by(Statement.said_at)
        ).first()
        assert said is not None
        statement_id, quote = said.id, said.quote
    model_of(providers).handlers["reply"] = lambda request: "I am here."
    ask(signed_in, "statement", statement_id)
    [request] = replies(providers)
    lines = found_in(request).splitlines()
    assert lines[1].startswith("[S1] ") or "[S1] " in lines[1]
    assert quote in lines[1]
    assert "] dread (" in found_in(request)
    assert "is asking about it" in shown(request)


def test_a_quote_of_a_source_taken_back_is_not_opened(
    signed_in: TestClient, account: Account, providers: Providers
) -> None:
    build(signed_in, providers)
    with user_session(account[0]) as session:
        said = session.scalars(select(Statement)).first()
        assert said is not None
        statement_id, source_id = said.id, said.source_id
    assert signed_in.delete(f"{API}/sources/{source_id}").status_code < 300
    model_of(providers).handlers["reply"] = lambda request: "I am here."
    ask(signed_in, "statement", statement_id)
    [request] = replies(providers)
    assert "is asking about it" not in shown(request)
