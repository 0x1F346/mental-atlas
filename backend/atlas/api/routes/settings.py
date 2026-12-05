"""The owner's settings. For now: whether each source kind waits for review (plan v2 6A)."""

from fastapi import APIRouter
from pydantic import BaseModel

from atlas.api.deps import AuthDep, DbDep
from atlas.domain.generated.vocabulary import SourceKind
from atlas.logging import get_logger
from atlas.review.modes import ReviewMode, review_modes, set_review_modes

router = APIRouter(tags=["settings"])
log = get_logger("atlas.api.settings")


class SettingsOut(BaseModel):
    # Every source kind. `always`: nothing reaches the atlas without the owner's commit.
    review_modes: dict[SourceKind, ReviewMode]


class SettingsIn(BaseModel):
    # Only the kinds to change.
    review_modes: dict[SourceKind, ReviewMode] = {}


@router.get("/settings")
def get_settings(db: DbDep) -> SettingsOut:
    return SettingsOut(review_modes=review_modes(db))


@router.put("/settings")
def put_settings(body: SettingsIn, db: DbDep, auth: AuthDep) -> SettingsOut:
    modes = set_review_modes(db, auth.user_id, body.review_modes)
    log.info("settings.updated", review_off=sum(m is ReviewMode.OFF for m in modes.values()))
    return SettingsOut(review_modes=modes)
