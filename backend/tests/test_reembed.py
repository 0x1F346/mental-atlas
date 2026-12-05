"""Re-embedding after the embedding model changes (M6-T7, D-062)."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.models import Node, Statement
from atlas.db.session import user_session
from atlas.pipeline.commit import embed_rows
from atlas.pipeline.concepts import load_existing
from atlas.pipeline.reembed import Reembedded, pending, reembed_batch, reembed_user
from atlas.providers.fakes import FakeEmbedder
from tests.support import Builder, build_first_session, build_second_session

OLD = FakeEmbedder()
NEW = FakeEmbedder(dimension=8, model="invented-model-v2")


def snapshot(session: Session) -> dict[uuid.UUID, tuple[object, ...]]:
    """Every row's content and provenance, which re-embedding must not touch."""
    rows: dict[uuid.UUID, tuple[object, ...]] = {}
    for s in session.scalars(select(Statement)):
        rows[s.id] = (s.text, s.run_id)
    for n in session.scalars(select(Node)):
        rows[n.id] = (n.name, n.description, n.state, n.status, n.run_id)
    return rows


def models(session: Session) -> set[tuple[str | None, int | None]]:
    rows = [*session.scalars(select(Statement)), *session.scalars(select(Node))]
    return {(row.embedding_model, row.embedding_dimension) for row in rows}


def an_atlas_on_the_old_model(user_id: uuid.UUID) -> None:
    with user_session(user_id) as session:
        builder = Builder(session, user_id)
        build_first_session(builder)
        build_second_session(builder)
    reembed_user(user_id, OLD)


def test_every_row_moves_to_the_new_model_and_nothing_else_changes(
    user_id: uuid.UUID, other_user_id: uuid.UUID
) -> None:
    an_atlas_on_the_old_model(user_id)
    an_atlas_on_the_old_model(other_user_id)
    with user_session(user_id) as session:
        before = snapshot(session)
        assert models(session) == {("fake-embedding", 256)}
        waiting = pending(session, NEW.model)

    done = reembed_user(user_id, NEW)

    assert (done.statements, done.nodes) == (waiting.statements, waiting.nodes)
    assert done.statements > 0 and done.nodes > 0
    with user_session(user_id) as session:
        assert models(session) == {("invented-model-v2", 8)}
        assert snapshot(session) == before
    with user_session(other_user_id) as session:
        assert models(session) == {("fake-embedding", 256)}


def test_a_second_run_embeds_nothing(user_id: uuid.UUID) -> None:
    an_atlas_on_the_old_model(user_id)
    reembed_user(user_id, NEW)
    again = reembed_user(user_id, NEW)
    assert (again.statements, again.nodes) == (0, 0)


def test_a_stopped_run_resumes_where_it_stopped(user_id: uuid.UUID) -> None:
    an_atlas_on_the_old_model(user_id)
    with user_session(user_id) as session:
        start = pending(session, NEW.model)
        first = reembed_batch(session, NEW, size=2)
    assert (first.statements, first.nodes) == (2, 2)
    with user_session(user_id) as session:
        left = pending(session, NEW.model)
    assert (left.statements, left.nodes) == (start.statements - 2, start.nodes - 2)

    rest = reembed_user(user_id, NEW)
    assert (rest.statements, rest.nodes) == (left.statements, left.nodes)
    with user_session(user_id) as session:
        assert pending(session, NEW.model) == Reembedded(0, 0)
        assert models(session) == {("invented-model-v2", 8)}


def test_matching_ignores_vectors_from_another_model(user_id: uuid.UUID) -> None:
    an_atlas_on_the_old_model(user_id)
    with user_session(user_id) as session:
        first = next(iter(load_existing(session).values()))
        embed_rows(NEW, [], [session.get_one(Node, uuid.UUID(first.id))])
    with user_session(user_id) as session:
        candidates = load_existing(session, NEW.model)
        everything = load_existing(session)
    assert len(candidates) == len(everything) > 1
    for candidate in candidates.values():
        if candidate.id == first.id:
            assert candidate.embedding is not None and len(candidate.embedding) == 8
        else:
            assert candidate.embedding is None
            assert everything[candidate.id].embedding is not None
