"""The owner's settings: whether each source kind waits for review (plan v2 6A), and
whether the quiet music plays (D-125)."""

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select

from atlas.api.deps import AuthDep, DbDep
from atlas.db.models import UserSettings
from atlas.domain.generated.vocabulary import SourceKind
from atlas.logging import get_logger
from atlas.review.modes import ReviewMode, review_modes, set_review_modes

router = APIRouter(tags=["settings"])
log = get_logger("atlas.api.settings")


class SettingsOut(BaseModel):
    # Every source kind. `always`: nothing reaches the atlas without the owner's commit.
    review_modes: dict[SourceKind, ReviewMode]
    # On until the owner turns it off.
    music: bool


class SettingsIn(BaseModel):
    # Only the kinds to change.
    review_modes: dict[SourceKind, ReviewMode] = {}
    # Left out, it stays as it is.
    music: bool | None = None


def _music(db: DbDep) -> bool:
    stored = db.scalar(select(UserSettings.music))
    return True if stored is None else stored


@router.get("/settings")
def get_settings(db: DbDep) -> SettingsOut:
    return SettingsOut(review_modes=review_modes(db), music=_music(db))


@router.put("/settings")
def put_settings(body: SettingsIn, db: DbDep, auth: AuthDep) -> SettingsOut:
    modes = set_review_modes(db, auth.user_id, body.review_modes)
    if body.music is not None:
        # The row is there: setting the review modes makes it when it is missing.
        row = db.scalars(select(UserSettings)).one()
        row.music = body.music
        row.updated_at = func.now()
        db.flush()
    log.info(
        "settings.updated",
        review_off=sum(m is ReviewMode.OFF for m in modes.values()),
        music_set=body.music is not None,
    )
    return SettingsOut(review_modes=modes, music=_music(db))
