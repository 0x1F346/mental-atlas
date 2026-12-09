"""A request's transaction is committed before its response is sent (review 2026-12, F-10)."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from atlas.api import deps
from atlas.api.routes import conversations as conversation_routes
from atlas.companion.session import companion_session
from atlas.db.session import user_session

API = "/api/v1"


def failing(real: Any) -> Any:
    """A session whose commit fails, as a constraint or a lost connection would."""

    @contextmanager
    def session_of(user_id: uuid.UUID) -> Iterator[Session]:
        with real(user_id) as session:
            yield session
            raise RuntimeError("an invented failure with invented content in its message")

    return session_of


def test_a_commit_that_fails_is_reported_as_a_failure_and_contained(
    signed_in: TestClient, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(deps, "user_session", failing(user_session))
    response = signed_in.get(f"{API}/sources")
    # Not a 200 followed by an error nobody hears of.
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    # And the error's message, which can hold content, is in no log line.
    assert "invented content" not in capfd.readouterr().err


def test_the_companions_transaction_is_committed_before_the_response_too(
    signed_in: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(conversation_routes, "companion_session", failing(companion_session))
    response = signed_in.get(f"{API}/companion")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
