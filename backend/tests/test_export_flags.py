"""What the owner deleted, rejected and changed: in the full export, flagged, and in
no curated export (M19-T5; plan v2 section 6A). Invented data only."""

import itertools
import json
import uuid
import zipfile
from pathlib import Path

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from atlas.db.live import SOFT_DELETABLE, all_rows
from atlas.db.models import Base, Edge, Evidence, Node, Statement
from atlas.db.session import user_session
from atlas.export import archive, profiles
from atlas.export.errors import Refused
from atlas.export.tables import EDIT_LOG, FLAG_MEANINGS, FLAGS, REVIEW_RECORD, SOFT_DELETED_ROWS
from atlas.providers.base import Providers
from tests.conftest import make_user
from tests.export_support import (
    BEFORE_NAME,
    DELETED_NAME,
    DERIVED_NAME,
    MERGED_NAME,
    NOW,
    REJECTED_NAME,
    fill_every_table,
)
from tests.test_export import lines, write
from tests.test_restore import changed, moved_out, restore_into


def delete_more(session: Session) -> dict[str, str]:
    """Soft-delete a statement with its quotes, and a relationship. Returns what a
    reader must not meet again: the quote, and the ids of everything deleted."""
    statement = session.scalars(
        select(Statement).where(Statement.speaker_role == "self").order_by(Statement.id)
    ).first()
    edge = session.scalars(select(Edge).order_by(Edge.id)).first()
    assert statement is not None and edge is not None
    links = list(session.scalars(select(Evidence.id).where(Evidence.statement_id == statement.id)))
    gone = {"deleted_at": NOW, "deleted_reason": "other"}
    session.execute(update(Statement).where(Statement.id == statement.id).values(**gone))
    session.execute(update(Evidence).where(Evidence.id.in_(links)).values(**gone))
    session.execute(update(Edge).where(Edge.id == edge.id).values(**gone))
    session.flush()
    session.expire_all()
    return {
        "quote": statement.quote,
        "statement": str(statement.id),
        "edge": str(edge.id),
        **{f"evidence {i}": str(link) for i, link in enumerate(links)},
    }


def test_every_table_that_keeps_deleted_rows_is_flagged() -> None:
    """A table that gains soft deletion later must be flagged, or this fails."""
    with_deleted_at = {
        table.name for table in Base.metadata.sorted_tables if "deleted_at" in table.columns
    }
    flagged = {name for name, flags in FLAGS.items() if SOFT_DELETED_ROWS in flags}
    assert flagged == with_deleted_at == {model.__tablename__ for model in SOFT_DELETABLE}
    assert FLAGS["review_decisions"] == (REVIEW_RECORD,)
    assert FLAGS["item_edits"] == (EDIT_LOG,)
    assert {flag for flags in FLAGS.values() for flag in flags} == set(FLAG_MEANINGS)


def test_the_full_export_holds_them_and_says_so(
    user_id: uuid.UUID, providers: Providers, tmp_path: Path
) -> None:
    filled = fill_every_table(user_id, providers)
    with user_session(user_id) as session:
        gone = delete_more(session)
    opened = write(user_id, providers, tmp_path)
    manifest = json.loads(opened.read(archive.MANIFEST))
    tables = manifest["tables"]

    # Flagged: the manifest names each such table, says what the flag means, and
    # counts the deleted rows, each of which carries when it was deleted.
    assert manifest["flags"] == FLAG_MEANINGS
    assert {name: entry["flags"] for name, entry in tables.items() if "flags" in entry} == {
        name: list(flags) for name, flags in FLAGS.items()
    }
    deleted = {
        name: entry["deleted_rows"] for name, entry in tables.items() if "deleted_rows" in entry
    }
    assert set(deleted) == {"statements", "nodes", "edges", "evidence"}
    assert deleted["statements"] == 1 and deleted["nodes"] == 1 and deleted["edges"] == 1
    assert deleted["evidence"] >= 1
    for name, count in deleted.items():
        rows = lines(opened, name)
        assert sum(row["deleted_at"] is not None for row in rows) == count, name
        assert all(row["deleted_reason"] is None or row["deleted_at"] for row in rows)
    assert "deleted_rows" not in tables["sources"] and "flags" not in tables["sources"]

    # Held: the rows themselves.
    nodes = {row["id"]: row for row in lines(opened, "nodes")}
    assert nodes[str(filled.deleted_node_id)]["name"] == DELETED_NAME
    assert gone["statement"] in {row["id"] for row in lines(opened, "statements")}
    assert gone["edge"] in {row["id"] for row in lines(opened, "edges")}
    assert tables["review_decisions"]["rows"] == 2
    assert tables["item_edits"]["rows"] == 1
    everything = b"".join(opened.read(name) for name in opened.namelist()).decode()
    for held in (DELETED_NAME, REJECTED_NAME, BEFORE_NAME, gone["quote"]):
        assert held in everything


@pytest.mark.parametrize(
    ("profile", "quotes", "people"),
    list(itertools.product(profiles.PROFILES, (False, True), (False, True))),
)
def test_no_curated_export_holds_any_of_them(
    profile: str, quotes: bool, people: bool, user_id: uuid.UUID, providers: Providers,
    tmp_path: Path,
) -> None:  # fmt: skip
    """Every profile, with every choice: nothing deleted, nothing rejected, nothing
    from the record of edits, and nothing derived or merged away."""
    filled = fill_every_table(user_id, providers)
    path = tmp_path / "curated.zip"
    with user_session(user_id) as session:
        gone = delete_more(session)
        live_quotes = set(session.scalars(select(Statement.quote)))
        every_quote = set(session.scalars(all_rows(select(Statement.quote))))
        assert every_quote - live_quotes == {gone["quote"]}
        counts = profiles.write(
            session, profile, {"include_quotes": quotes, "include_people": people}, path
        )
    with zipfile.ZipFile(path) as opened:
        everything = b"\n".join(opened.read(name) for name in opened.namelist()).decode()
        document = json.loads(opened.read(profiles.PROFILE_JSON))

    # The export is not empty, so the absences below mean something.
    assert counts["concepts"] >= 1 and document["concepts"]
    assert (counts["quotes"] > 0) == quotes
    for absent in (
        DELETED_NAME,  # a soft-deleted concept
        gone["quote"],  # a soft-deleted statement's quote
        REJECTED_NAME,  # an item rejected in review
        BEFORE_NAME,  # a value from the record of edits
        DERIVED_NAME,  # what an analysis job derived
        MERGED_NAME,  # a concept folded into another
        str(filled.deleted_node_id),
        *(value for key, value in gone.items() if key != "quote"),
    ):
        assert absent not in everything, absent
    assert not {
        "review_decisions",
        "review_notes",
        "item_edits",
        "deleted_at",
        "deleted_reason",
    } & set(everything.replace('"', " ").split())


def test_what_was_deleted_must_come_back_deleted(
    user_id: uuid.UUID, providers: Providers, tmp_path: Path
) -> None:
    """An archive whose deleted rows were made live again by hand is refused."""
    fill_every_table(user_id, providers)

    def undelete(name: str, data: bytes) -> bytes | None:
        if name != archive.table_path("nodes"):
            return data
        rows = [json.loads(line) for line in data.splitlines()]
        for row in rows:
            row["deleted_at"] = row["deleted_reason"] = None
        return "".join(json.dumps(row) + "\n" for row in rows).encode()

    path = changed(moved_out(user_id, providers, tmp_path), undelete)
    target = make_user()
    with pytest.raises(Refused) as refused:
        restore_into(target, path, providers, tmp_path)
    assert refused.value.code == "archive_incomplete"
    with user_session(target) as session:
        assert [node.name for node in session.scalars(select(Node))] == ["Me"]
