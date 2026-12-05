"""Embed the atlas again after the embedding model changes (M6-T7, D-062).

Vectors from two models cannot be compared, so every statement and node whose
vector came from another model, or that has none, is embedded again with the
configured one. Only the vector and its model and dimension change: no text,
state or run_id. Each batch commits on its own, and rows already on the
configured model are skipped, so a run that stops midway resumes where it
stopped and a second run does nothing.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from atlas.db.models import Node, Statement
from atlas.db.session import user_session
from atlas.pipeline.commit import EMBED_BATCH, embed_rows
from atlas.providers.base import Embedder


@dataclass
class Reembedded:
    statements: int = 0
    nodes: int = 0


def pending(session: Session, model: str) -> Reembedded:
    """How many rows of the session's user are not yet on `model`."""
    statements = session.scalar(
        select(func.count())
        .select_from(Statement)
        .where(Statement.embedding_model.is_distinct_from(model))
    )
    nodes = session.scalar(
        select(func.count()).select_from(Node).where(Node.embedding_model.is_distinct_from(model))
    )
    return Reembedded(statements or 0, nodes or 0)


def reembed_batch(session: Session, embedder: Embedder, size: int = EMBED_BATCH) -> Reembedded:
    """Embed up to `size` statements and `size` nodes that are not on the embedder's model."""
    statements = list(
        session.scalars(
            select(Statement)
            .where(Statement.embedding_model.is_distinct_from(embedder.model))
            .order_by(Statement.id)
            .limit(size)
        )
    )
    nodes = list(
        session.scalars(
            select(Node)
            .where(Node.embedding_model.is_distinct_from(embedder.model))
            .order_by(Node.id)
            .limit(size)
        )
    )
    embed_rows(embedder, statements, nodes)
    session.flush()
    return Reembedded(len(statements), len(nodes))


def reembed_user(
    user_id: uuid.UUID, embedder: Embedder, engine: Engine | None = None
) -> Reembedded:
    """Re-embed one user's atlas, one committed batch at a time."""
    total = Reembedded()
    while True:
        with user_session(user_id, engine) as session:
            done = reembed_batch(session, embedder)
        if not (done.statements or done.nodes):
            return total
        total.statements += done.statements
        total.nodes += done.nodes
