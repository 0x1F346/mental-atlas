"""Framework overlays (M29-T2): a framework's name for each kind of concept, shown on
the map beside the plain one when the owner turns the framework on."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from atlas.api.deps import AuthDep, DbDep
from atlas.api.errors import ApiError
from atlas.domain.generated.vocabulary import NodeType
from atlas.logging import get_logger
from atlas.overlays import labels

router = APIRouter(tags=["overlays"])
log = get_logger("atlas.api.overlays")

# The address names a framework and a kind of concept from fixed lists, never free text.
FrameworkKey = Literal["cbt", "act", "nvc"]


class OverlayTerm(BaseModel):
    node_type: NodeType
    # What this kind of concept is called in the framework.
    term: str


class FrameworkOut(BaseModel):
    key: str
    name: str
    terms: list[OverlayTerm]


class OverlayList(BaseModel):
    frameworks: list[FrameworkOut]


class TermIn(BaseModel):
    term: str = Field(min_length=1, max_length=labels.MAX_TERM_CHARS)


def _listing(db: DbDep) -> OverlayList:
    found = labels.listing(db)
    order = {node_type.value: index for index, node_type in enumerate(NodeType)}
    return OverlayList(
        frameworks=[
            FrameworkOut(
                key=framework.key,
                name=framework.name,
                terms=[
                    OverlayTerm(node_type=NodeType(node_type), term=term)
                    for node_type, term in sorted(
                        found[framework.key].items(), key=lambda item: order[item[0]]
                    )
                ],
            )
            for framework in labels.FRAMEWORKS
        ]
    )


@router.get("/overlays")
def list_overlays(auth: AuthDep, db: DbDep) -> OverlayList:
    """The frameworks and their terms. The starting terms are made on the first read."""
    labels.ensure(db, auth.user_id)
    return _listing(db)


@router.put("/overlays/{framework}/{node_type}")
def put_term(
    framework: FrameworkKey, node_type: NodeType, body: TermIn, auth: AuthDep, db: DbDep
) -> OverlayList:
    """Change what one kind of concept is called in a framework."""
    labels.ensure(db, auth.user_id)
    try:
        labels.put(db, auth.user_id, framework, node_type.value, body.term)
    except labels.OverlayError as error:
        raise ApiError(error.status, error.code, error.message) from error
    log.info("overlays.term_set", framework=framework, node_type=node_type.value)
    return _listing(db)


@router.delete("/overlays/{framework}/{node_type}")
def remove_term(
    framework: FrameworkKey, node_type: NodeType, auth: AuthDep, db: DbDep
) -> OverlayList:
    """Take one kind of concept out of a framework."""
    labels.ensure(db, auth.user_id)
    try:
        labels.remove(db, framework, node_type.value)
    except labels.OverlayError as error:
        raise ApiError(error.status, error.code, error.message) from error
    return _listing(db)
