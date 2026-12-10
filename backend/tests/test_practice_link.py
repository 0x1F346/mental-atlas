"""Linking a practice to a coping tool, and Ljós naming it (M24-T5; plan v2 section
9.7). Invented data only."""

import datetime
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update

from atlas.companion import practices as named
from atlas.companion.handles import Handles
from atlas.companion.session import companion_session
from atlas.db.models import Node, Practice
from atlas.db.session import user_session
from atlas.providers.base import ConversationRequest, Providers
from tests.support import Builder
from tests.test_memory import answer, handle_of, model_of, replies, say, start

API = "/api/v1"
UTC = datetime.UTC
LINK = {"title": "Evening body scan", "url": "https://app.invalid/scan", "kind": "meditation"}
OWNER_LINE = "An invented line about not knowing what to do this evening."


def _atlas(user_id: uuid.UUID) -> dict[str, uuid.UUID]:
    with user_session(user_id) as session:
        built = Builder(session, user_id).source("An invented session", datetime.datetime.now(UTC))
        ids = {
            "walk": built.node("behaviour", "walking by the water", "coping_tool").id,
            "plain": built.node("behaviour", "checking the phone").id,
            "feeling": built.node("feeling", "dread").id,
        }
        session.flush()
        return ids


def _practice(client: TestClient) -> str:
    made = client.post(f"{API}/practices", json=LINK)
    assert made.status_code == 201
    return str(made.json()["id"])


def _link(client: TestClient, practice_id: str, node_id: uuid.UUID | None) -> Any:
    return client.patch(
        f"{API}/practices/{practice_id}",
        json={"coping_tool_id": str(node_id) if node_id else None},
    )


def _block(request: ConversationRequest) -> str | None:
    for part in request.system:
        if part.text.startswith("Practices."):
            return part.text
    return None


def test_a_practice_is_linked_to_a_coping_tool_and_to_nothing_else(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    ids = _atlas(account[0])
    practice = _practice(signed_in)
    listed = signed_in.get(f"{API}/practices").json()
    assert [tool["name"] for tool in listed["coping_tools"]] == ["walking by the water"]

    for other in (ids["plain"], ids["feeling"], uuid.uuid4()):
        refused = _link(signed_in, practice, other)
        assert refused.status_code == 422
        assert refused.json()["error"]["code"] == "not_a_coping_tool"

    linked = _link(signed_in, practice, ids["walk"])
    assert linked.status_code == 200
    assert linked.json()["coping_tool_id"] == str(ids["walk"])
    assert linked.json()["coping_tool_name"] == "walking by the water"
    # Another change leaves the link alone; null takes it away.
    kept = signed_in.patch(f"{API}/practices/{practice}", json={"minutes": 10}).json()
    assert kept["coping_tool_id"] == str(ids["walk"])
    gone = _link(signed_in, practice, None).json()
    assert gone["coping_tool_id"] is None and gone["coping_tool_name"] is None


def test_a_built_in_practice_can_be_linked_and_the_atlas_is_not_changed(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    ids = _atlas(account[0])
    with user_session(account[0]) as session:
        before = session.execute(
            select(Node.id, Node.name, Node.kind, Node.attributes).order_by(Node.id)
        ).all()
    built = signed_in.get(f"{API}/practices").json()["practices"][0]
    assert built["origin"] == "built_in"
    assert _link(signed_in, built["id"], ids["walk"]).status_code == 200
    with user_session(account[0]) as session:
        assert session.execute(
            select(Node.id, Node.name, Node.kind, Node.attributes).order_by(Node.id)
        ).all() == (before)


def test_another_owners_coping_tool_cannot_be_linked(
    signed_in: TestClient, other_user_id: uuid.UUID
) -> None:
    theirs = _atlas(other_user_id)
    assert _link(signed_in, _practice(signed_in), theirs["walk"]).status_code == 422


def test_ljos_is_given_a_linked_practice_by_name_and_may_cite_its_coping_tool(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    ids = _atlas(user_id)
    practice = _practice(signed_in)
    say(signed_in, start(signed_in), OWNER_LINE)
    assert _block(replies(providers)[-1]) is None

    _link(signed_in, practice, ids["walk"])

    def reply(request: ConversationRequest) -> dict[str, Any]:
        return answer(
            "Walking by the water is something you have turned to. "
            "Your practice Evening body scan is there too, if you want it.",
            [handle_of(request, "Evening body scan")],
        )

    model_of(providers).handlers["reply"] = reply
    events = say(signed_in, start(signed_in), OWNER_LINE)
    assert "failed" not in [event["type"] for event in events]
    block = _block(replies(providers)[-1])
    assert block is not None and 'the practice "Evening body scan"' in block
    assert "walking by the water" in block
    # The name and nothing else: not where it lives and not its words.
    assert "app.invalid" not in block
    cited = events[-1]["turn"]["cited"]
    assert [(c["kind"], c["label"]) for c in cited] == [("node", "walking by the water")]


def test_a_draft_or_a_deleted_coping_tool_is_never_named(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    user_id = account[0]
    ids = _atlas(user_id)
    practice = _practice(signed_in)
    _link(signed_in, practice, ids["walk"])
    with user_session(user_id) as session:
        session.execute(update(Practice).where(Practice.origin == "link").values(status="draft"))
    with companion_session(user_id) as session:
        assert named.block(session, Handles()) is None
    with user_session(user_id) as session:
        session.execute(update(Practice).where(Practice.origin == "link").values(status="ready"))
    with companion_session(user_id) as session:
        assert named.block(session, Handles()) is not None
    with user_session(user_id) as session:
        session.execute(update(Node).where(Node.id == ids["walk"]).values(deleted_at=func.now()))
    with companion_session(user_id) as session:
        assert named.block(session, Handles()) is None
    shown = signed_in.get(f"{API}/practices").json()
    assert shown["coping_tools"] == []
    assert [p["coping_tool_name"] for p in shown["practices"] if p["origin"] == "link"] == [None]


def test_the_companion_role_reads_practices_and_nothing_of_their_sessions(
    account: tuple[uuid.UUID, str],
) -> None:
    with companion_session(account[0]) as session:

        def may(table: str, privilege: str) -> bool:
            return bool(
                session.scalar(
                    text("SELECT has_table_privilege(current_user, :t, :p)"),
                    {"t": table, "p": privilege},
                )
            )

        assert may("practices", "SELECT")
        assert not any(may("practices", p) for p in ("INSERT", "UPDATE", "DELETE"))
        assert not any(
            may("practice_sessions", p) for p in ("SELECT", "INSERT", "UPDATE", "DELETE")
        )
