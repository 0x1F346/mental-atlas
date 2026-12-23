"""The owner's library of practices (M24-T1 and T2).

Three origins: a built-in script, a link to an app or page of the owner's own, and a
script generated from the atlas (`generate.py`). Nothing here asks a model anything.
"""

import datetime
import uuid
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.models import Node, Practice
from atlas.domain.generated.vocabulary import NodeType, RecordState
from atlas.practices.errors import PracticeError

KINDS = ("meditation", "breathwork", "guided", "other")
BUILT_IN, GENERATED, LINK = "built_in", "generated", "link"
DRAFT, READY = "draft", "ready"
MAX_TITLE_CHARS = 120
MAX_URL_CHARS = 2000
MAX_SCRIPT_CHARS = 12_000
MAX_MINUTES = 240
COPING_TOOL = "coping_tool"


def clean_title(title: str) -> str:
    cleaned = " ".join(title.split())
    if not cleaned:
        raise PracticeError("title_empty", "Give it a name.")
    if len(cleaned) > MAX_TITLE_CHARS:
        raise PracticeError("title_too_long", "That name is too long.")
    return cleaned


def clean_url(url: str) -> str:
    """A link the owner's own device opens. The app never fetches it."""
    cleaned = url.strip()
    try:
        parts = urlsplit(cleaned)
    except ValueError as error:
        raise PracticeError("link_invalid", "That is not a link.") from error
    if (
        parts.scheme not in ("http", "https")
        or not parts.hostname
        or len(cleaned) > MAX_URL_CHARS
        or any(ch.isspace() for ch in cleaned)
    ):
        raise PracticeError("link_invalid", "Give a link that starts with https://.")
    # "Https://App.Example" is the same link in lower case, which is how it is kept: the
    # table takes only `http://` and `https://` as written.
    userinfo, at, host = parts.netloc.rpartition("@")
    return urlunsplit(parts._replace(netloc=f"{userinfo}{at}{host.lower()}"))


def _kind(kind: str) -> str:
    if kind not in KINDS:
        raise PracticeError("kind_unknown", "No such kind of practice.")
    return kind


def _minutes(minutes: int | None) -> int | None:
    if minutes is not None and not 1 <= minutes <= MAX_MINUTES:
        raise PracticeError("minutes_out_of_range", "Give a length between 1 and 240 minutes.")
    return minutes


def get(session: Session, practice_id: uuid.UUID) -> Practice:
    row = session.get(Practice, practice_id)
    if row is None:
        raise PracticeError("practice_not_found", "No such practice.", status=404)
    return row


def listing(session: Session) -> list[Practice]:
    """Every practice, built-in ones first, then by name."""
    rows = list(session.scalars(select(Practice)))
    order = {BUILT_IN: 0, LINK: 1, GENERATED: 1}
    rows.sort(key=lambda row: (order.get(row.origin, 2), row.title.lower(), str(row.id)))
    return rows


def create_link(
    session: Session,
    user_id: uuid.UUID,
    *,
    title: str,
    url: str,
    kind: str = "other",
    minutes: int | None = None,
) -> Practice:
    """A practice that lives in an app or on a page of the owner's own."""
    row = Practice(
        user_id=user_id,
        kind=_kind(kind),
        title=clean_title(title),
        origin=LINK,
        url=clean_url(url),
        minutes=_minutes(minutes),
        status=READY,
    )
    session.add(row)
    session.flush()
    return row


def change(
    session: Session,
    row: Practice,
    *,
    title: str | None = None,
    url: str | None = None,
    kind: str | None = None,
    minutes: int | None = None,
    script: str | None = None,
    reviewed: bool | None = None,
    now: datetime.datetime | None = None,
) -> Practice:
    """Correct a practice. A built-in one is as it is. `script` is for a generated
    practice, which the owner may reword; `reviewed` is the owner saying a generated
    draft may be used."""
    if row.origin == BUILT_IN and any(v is not None for v in (title, url, kind, minutes, script)):
        raise PracticeError("built_in_fixed", "A built-in practice cannot be changed.", 409)
    if title is not None:
        row.title = clean_title(title)
    if kind is not None:
        row.kind = _kind(kind)
    if minutes is not None:
        row.minutes = _minutes(minutes)
    if url is not None:
        if row.origin != LINK:
            raise PracticeError("not_a_link", "Only a link has an address.", 409)
        row.url = clean_url(url)
    if script is not None:
        if row.origin != GENERATED:
            raise PracticeError("not_generated", "Only a generated practice has a script.", 409)
        text = script.strip()
        if not text:
            raise PracticeError("script_empty", "A practice needs its words.")
        if len(text) > MAX_SCRIPT_CHARS:
            raise PracticeError("script_too_long", "That is too long for one practice.")
        row.script = text
    if reviewed:
        row.status = READY
        row.reviewed_at = now or datetime.datetime.now(datetime.UTC)
    row.updated_at = func.now()
    session.flush()
    return row


def remove(session: Session, row: Practice) -> None:
    """Remove a practice and the record of its sessions. A note written after one
    stays: it is a source of its own. A built-in practice stays."""
    if row.origin == BUILT_IN:
        raise PracticeError("built_in_fixed", "A built-in practice cannot be removed.", 409)
    session.delete(row)
    session.flush()


def coping_tools(session: Session) -> list[Node]:
    """The coping tools in the atlas a practice can be linked to, by name. Read through
    the shared filter, so a deleted one is not offered."""
    return list(
        session.scalars(
            select(Node)
            .where(
                Node.type == NodeType.BEHAVIOUR.value,
                Node.kind == COPING_TOOL,
                Node.state == RecordState.ACTIVE.value,
            )
            .order_by(Node.normalized_name, Node.id)
        )
    )


def link(session: Session, row: Practice, node_id: uuid.UUID | None) -> Practice:
    """Link a practice to a coping tool already in the atlas, or with None take the
    link away. Only the owner does this. The atlas is not changed: the practice points
    at the item, and nothing is written to layers 2 to 4."""
    if node_id is not None and node_id not in {node.id for node in coping_tools(session)}:
        raise PracticeError("not_a_coping_tool", "That is not a coping tool in your atlas.")
    row.coping_tool_id = node_id
    row.updated_at = func.now()
    session.flush()
    return row
