"""The owner's settings: whether each source kind waits for review (plan v2 6A), whether
the quiet music plays (D-125), which framework Ljós leans on (D-152) and which short
explanations they have put away (D-153)."""

import uuid
from enum import StrEnum

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select

from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.companion import frameworks
from atlas.companion.frameworks import Framework
from atlas.db.models import Node, UserSettings
from atlas.domain.generated.vocabulary import SourceKind
from atlas.graph.store import owner_name
from atlas.logging import get_logger
from atlas.review.modes import ReviewMode, review_modes, set_review_modes

router = APIRouter(tags=["settings"])
log = get_logger("atlas.api.settings")


class Hint(StrEnum):
    """The short explanations shown once each over the atlas (D-153)."""

    REVIEW = "review"
    RUNE = "rune"
    CONSTELLATION = "constellation"
    LJOS = "ljos"


class SettingsOut(BaseModel):
    # Every source kind. `always`: nothing reaches the atlas without the owner's commit.
    review_modes: dict[SourceKind, ReviewMode]
    # On until the owner turns it off.
    music: bool
    companion_framework: Framework
    hints_seen: list[Hint]


class SettingsIn(BaseModel):
    # Only the kinds to change.
    review_modes: dict[SourceKind, ReviewMode] = {}
    # Left out, each of these stays as it is.
    music: bool | None = None
    companion_framework: Framework | None = None
    # All of them, in place of what was there. Empty to be shown each once more.
    hints_seen: set[Hint] | None = None


def _settings(db: DbDep) -> SettingsOut:
    music = db.scalar(select(UserSettings.music))
    return SettingsOut(
        review_modes=review_modes(db),
        music=True if music is None else music,
        companion_framework=frameworks.chosen(db),
        hints_seen=[Hint(name) for name in db.scalar(select(UserSettings.hints_seen)) or []],
    )


class OwnerOut(BaseModel):
    """The owner's own rune, whose name is what they are called (D-166)."""

    node_id: uuid.UUID
    name: str | None


@router.get("/profile")
def get_profile(db: DbDep) -> OwnerOut:
    own = db.scalars(select(Node).where(Node.attributes["is_self"].as_boolean().is_(True))).first()
    if own is None:
        raise ApiError(404, "node_not_found", "No such concept.")
    return OwnerOut(node_id=own.id, name=owner_name(db))


@router.get("/settings")
def get_settings(db: DbDep) -> SettingsOut:
    return _settings(db)


@router.put("/settings")
def put_settings(body: SettingsIn, db: DbDep, auth: AuthDep) -> SettingsOut:
    modes = set_review_modes(db, auth.user_id, body.review_modes)
    # The row is there: setting the review modes makes it when it is missing.
    row = db.scalars(select(UserSettings)).one()
    if body.music is not None:
        row.music = body.music
    if body.companion_framework is not None:
        row.companion_framework = body.companion_framework
    if body.hints_seen is not None:
        row.hints_seen = sorted(body.hints_seen)
    row.updated_at = func.now()
    db.flush()
    log.info(
        "settings.updated",
        review_off=sum(m is ReviewMode.OFF for m in modes.values()),
        music_set=body.music is not None,
        framework_set=body.companion_framework is not None,
    )
    return _settings(db)
