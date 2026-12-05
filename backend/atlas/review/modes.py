"""`review_mode` per source kind: `always` (the default) or `off`."""

import uuid
from enum import StrEnum

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.models import UserSettings
from atlas.domain.generated.vocabulary import SourceKind


class ReviewMode(StrEnum):
    ALWAYS = "always"
    OFF = "off"


def review_modes(session: Session) -> dict[SourceKind, ReviewMode]:
    """The current user's mode for every source kind. A kind not set is `always`."""
    stored = session.scalar(select(UserSettings.review_modes)) or {}
    return {kind: ReviewMode(stored.get(kind.value, ReviewMode.ALWAYS)) for kind in SourceKind}


def review_mode(session: Session, kind: str) -> ReviewMode:
    return review_modes(session)[SourceKind(kind)]


def set_review_modes(
    session: Session, user_id: uuid.UUID, modes: dict[SourceKind, ReviewMode]
) -> dict[SourceKind, ReviewMode]:
    settings = session.scalar(select(UserSettings))
    if settings is None:
        settings = UserSettings(user_id=user_id, review_modes={})
        session.add(settings)
    settings.review_modes = {
        **settings.review_modes,
        **{kind.value: mode.value for kind, mode in modes.items()},
    }
    settings.updated_at = func.now()
    session.flush()
    return review_modes(session)
