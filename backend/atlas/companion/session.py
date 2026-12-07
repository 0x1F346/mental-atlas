"""The database session of a companion request.

A companion request works as the role `atlas_companion` for its whole transaction.
That role can read what the application reads and write only the companion's own
tables, so nothing on the companion path can write layers 2 to 4, whatever its code
does (rule 12). The row-level security policies apply to it as to the application.

This is the only module that switches role. `tests/test_companion_guard.py` checks
that the companion package and its routes open no other kind of session.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from atlas.db.session import user_session

COMPANION_ROLE = "atlas_companion"


@contextmanager
def companion_session(user_id: uuid.UUID, engine: Engine | None = None) -> Iterator[Session]:
    """One transaction scoped to `user_id` and held to the companion's permissions."""
    with user_session(user_id, engine) as session:
        # LOCAL: the role lasts for this transaction only and never leaks to the pool.
        session.execute(text(f"SET LOCAL ROLE {COMPANION_ROLE}"))
        yield session
