"""The companion path reads the atlas and never writes it (rule 12).

A companion request works as the database role `atlas_companion`. These tests prove
that the role cannot write layers 2 to 4 or anything else outside the companion's own
tables, that it still sees only its own user's rows, and that the companion's code
opens no other kind of session.
"""

import ast
import re
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from atlas.companion.session import COMPANION_ROLE, companion_session
from atlas.db.models import (
    Base,
    Conversation,
    Edge,
    Evidence,
    Node,
    NodeAlias,
    Statement,
)
from atlas.db.session import user_session
from atlas.providers.base import Providers
from tests.support import Builder, build_first_session

API = "/api/v1"
ROOT = Path(__file__).resolve().parents[1] / "atlas"

# Everything a companion request may write. Each later milestone that widens this
# list does so in a migration and here, in one place.
COMPANION_WRITES: dict[str, set[str]] = {
    "conversations": {"INSERT", "UPDATE"},
    "conversation_turns": {"INSERT", "UPDATE"},
    "companion_state": {"INSERT", "UPDATE"},
    "provider_calls": {"INSERT", "UPDATE"},
    # A class and a time; never changed once written.
    "safety_events": {"INSERT"},
    # What he noticed in an owner turn; a note is never evidence.
    "companion_notes": {"INSERT", "UPDATE"},
    # The curiosity queue is the worker's; he only marks a candidate as asked.
    "question_candidates": {"UPDATE"},
    # A "not now" the owner has just given him; he can never remove one.
    "topic_preferences": {"INSERT", "UPDATE"},
}
# Layers 2 to 4: statements; concepts and relationships with their evidence; what is
# derived from them.
ATLAS_TABLES = (
    "statements",
    "nodes",
    "node_aliases",
    "edges",
    "evidence",
    "resolution_decisions",
    "map_positions",
    "map_layouts",
)


def all_tables() -> list[str]:
    return sorted(table.name for table in Base.metadata.sorted_tables)


def test_the_companion_role_can_write_only_its_own_tables(db: Session) -> None:
    for table in all_tables():
        for privilege in ("INSERT", "UPDATE", "DELETE", "TRUNCATE"):
            allowed = db.scalar(
                text("SELECT has_table_privilege(:role, :table, :privilege)"),
                {"role": COMPANION_ROLE, "table": table, "privilege": privilege},
            )
            expected = privilege in COMPANION_WRITES.get(table, set())
            assert allowed is expected, f"{privilege} on {table}"
    assert set(ATLAS_TABLES) <= set(all_tables()) - set(COMPANION_WRITES)


def test_the_companion_role_has_no_way_around_its_limits(db: Session) -> None:
    role = db.execute(
        text(
            "SELECT rolsuper, rolbypassrls, rolcreaterole, rolcanlogin FROM pg_roles "
            "WHERE rolname = :role"
        ),
        {"role": COMPANION_ROLE},
    ).one()
    assert tuple(role) == (False, False, False, False)
    # It owns nothing, so it cannot grant itself anything.
    owned = db.scalar(
        text("SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tableowner = :role"),
        {"role": COMPANION_ROLE},
    )
    assert owned == 0


@pytest.mark.parametrize("table", ATLAS_TABLES)
def test_a_companion_session_cannot_change_the_atlas(user_id: uuid.UUID, table: str) -> None:
    with user_session(user_id) as session:
        build_first_session(Builder(session, user_id))
    for statement in (
        f"DELETE FROM {table}",
        f"UPDATE {table} SET created_at = now()",
        f"INSERT INTO {table} SELECT * FROM {table}",
    ):
        with pytest.raises(DBAPIError) as refused, companion_session(user_id) as session:
            session.execute(text(statement))
        assert "permission denied" in str(refused.value)


def test_a_companion_session_refuses_writes_made_through_the_models(user_id: uuid.UUID) -> None:
    with user_session(user_id) as session:
        build_first_session(Builder(session, user_id))
        before = {
            model.__tablename__: session.scalar(select(func.count()).select_from(model))
            for model in (Statement, Node, NodeAlias, Edge, Evidence)
        }
    with pytest.raises(DBAPIError), companion_session(user_id) as session:
        node = session.scalars(select(Node).where(Node.is_system.is_(False))).first()
        assert node is not None
        node.name = "changed by the companion"
        session.flush()
    with pytest.raises(DBAPIError), companion_session(user_id) as session:
        session.add(
            Node(
                user_id=user_id,
                type="feeling",
                name="made up",
                normalized_name="made up",
                status="hypothesis",
                schema_version=1,
            )
        )
        session.flush()
    with user_session(user_id) as session:
        after = {
            model.__tablename__: session.scalar(select(func.count()).select_from(model))
            for model in (Statement, Node, NodeAlias, Edge, Evidence)
        }
        assert after == before
        assert session.scalar(select(func.count()).where(Node.name.like("%companion%"))) == 0


def test_a_companion_session_reads_the_atlas_and_writes_a_conversation(
    user_id: uuid.UUID, other_user_id: uuid.UUID
) -> None:
    with user_session(user_id) as session:
        build_first_session(Builder(session, user_id))
    with user_session(other_user_id) as session:
        session.add(Conversation(user_id=other_user_id))
    with companion_session(user_id) as session:
        assert session.scalar(text("SELECT current_user")) == COMPANION_ROLE
        assert (session.scalar(select(func.count()).select_from(Statement)) or 0) > 0
        session.add(Conversation(user_id=user_id))
        session.flush()
        # Row-level security still holds: only this user's conversation is visible.
        assert session.scalar(select(func.count()).select_from(Conversation)) == 1
    # A conversation for another user is refused by the policy.
    with pytest.raises(DBAPIError), companion_session(user_id) as session:
        session.add(Conversation(user_id=other_user_id))
        session.flush()


def test_the_role_ends_with_the_transaction(user_id: uuid.UUID) -> None:
    with companion_session(user_id) as session:
        connection = session.connection().connection.dbapi_connection
        assert session.scalar(text("SELECT current_user")) == COMPANION_ROLE
    with user_session(user_id) as session:
        # Whichever pooled connection this is, the role did not come with it.
        assert session.scalar(text("SELECT current_user")) != COMPANION_ROLE
    assert connection is not None


def test_a_whole_conversation_leaves_the_atlas_untouched(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    with user_session(user_id) as session:
        build_first_session(Builder(session, user_id))

    def atlas_rows() -> dict[str, tuple[int, str | None]]:
        with user_session(user_id) as session:
            return {
                table: tuple(
                    session.execute(
                        text(
                            f"SELECT count(*), md5(string_agg(t::text, '' ORDER BY id)) FROM {table} t"
                        )
                    ).one()
                )
                for table in ATLAS_TABLES
            }

    before = atlas_rows()
    conversation = signed_in.post(f"{API}/conversations", json={}).json()
    for words in ("I felt dread before the review.", "Dana is my manager."):
        sent = signed_in.post(
            f"{API}/conversations/{conversation['id']}/turns", json={"text": words}
        )
        assert sent.status_code == 200
    signed_in.post(f"{API}/conversations/{conversation['id']}/end")
    assert atlas_rows() == before


SWITCHES_ROLE = re.compile(
    r"\b(SET\s+(LOCAL\s+|SESSION\s+)?ROLE|RESET\s+ROLE|SESSION\s+AUTHORIZATION)\b", re.IGNORECASE
)


def _calls_and_names(path: Path) -> tuple[set[str], str]:
    source = path.read_text()
    names = {
        node.id if isinstance(node, ast.Name) else node.attr
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Name | ast.Attribute)
    }
    return names, source


def test_the_companion_code_opens_only_companion_sessions() -> None:
    """Nothing in the companion package or its routes may open an ordinary session,
    take the request's ordinary session, or switch role by hand."""
    files = [*(ROOT / "companion").rglob("*.py"), ROOT / "api/routes/conversations.py"]
    assert len(files) >= 5
    for path in files:
        names, source = _calls_and_names(path)
        if path.name == "session.py":
            # The one place that switches role, on top of an ordinary user session.
            assert "SET LOCAL ROLE" in source
            continue
        assert not names & {
            "user_session",
            "anonymous_session",
            "DbDep",
            "user_db",
            "get_engine",
        }, path
        assert not SWITCHES_ROLE.search(source), path
