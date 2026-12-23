"""When the chapters of the owner's life were (D-121). Which chapter a concept belongs to
is an edit of the concept (`PATCH /nodes/{id}`, `chapters`), logged like any other."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.api.routes.map import ChaptersOut, chapters_out
from atlas.domain.chapters import (
    ADOLESCENCE_FROM,
    ADULTHOOD_FROM,
    MAX_AGE,
    MIN_AGE,
    ChapterSettings,
)
from atlas.graph.chapters import chapter_settings, set_chapter_settings, this_year
from atlas.logging import get_logger

router = APIRouter(tags=["chapters"])
log = get_logger("atlas.api.chapters")

EARLIEST_YEAR = 1900


class ChaptersIn(BaseModel):
    # Null takes the year away again: dates then place nothing.
    birth_year: int | None
    adolescence_from: int = Field(default=ADOLESCENCE_FROM, ge=MIN_AGE, le=MAX_AGE)
    adulthood_from: int = Field(default=ADULTHOOD_FROM, ge=MIN_AGE, le=MAX_AGE)


@router.get("/chapters")
def get_chapters(db: DbDep) -> ChaptersOut:
    return chapters_out(chapter_settings(db))


@router.put("/chapters")
def put_chapters(body: ChaptersIn, db: DbDep, auth: AuthDep) -> ChaptersOut:
    """Set the birth year and the two ages. Nothing in the atlas changes: only where its
    dated concepts are shown."""
    if body.birth_year is not None and not EARLIEST_YEAR <= body.birth_year <= this_year():
        raise ApiError(422, "birth_year_out_of_range", "That year cannot be a birth year.")
    if body.adolescence_from >= body.adulthood_from:
        raise ApiError(422, "chapters_out_of_order", "Adulthood starts after adolescence.")
    saved = set_chapter_settings(
        db,
        auth.user_id,
        ChapterSettings(body.birth_year, body.adolescence_from, body.adulthood_from),
    )
    log.info("chapters.updated", year_set=saved.birth_year is not None)
    return chapters_out(saved)
