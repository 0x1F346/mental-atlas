"""Write a full export: one archive that holds everything (M19-T1).

    manifest.json            what this is, and how many rows of each table it holds
    vocabulary/atlas.yaml    the vocabulary the rows were written under
    tables/<table>.jsonl     one file per table, one row per line
    files.jsonl              one line per file: its key, content type and size
    files/<key>              the original media, the derived audio, the raw provider
                             responses and the photographed journal pages

Everything is read in one snapshot, so the tables agree with each other however long
the writing takes. Deleted rows, the runs of trials and what the analysis jobs
derived are all here: the archive is the whole of what the instance holds.
"""

import datetime
import json
import uuid
import zipfile
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import ColumnElement, Table, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from atlas.db.live import all_rows, with_derived, with_trials
from atlas.domain.generated.vocabulary import VOCABULARY_VERSION
from atlas.export import codec
from atlas.export.tables import (
    FILE_KEYS,
    FLAG_MEANINGS,
    FLAGS,
    NOT_EXPORTED,
    SOFT_DELETED_ROWS,
    exported_columns,
    exported_tables,
    model_of,
)
from atlas.providers.base import BlobStore
from atlas.settings import REPO_ROOT

FORMAT = "mental-atlas-export"
FORMAT_VERSION = 1
MANIFEST = "manifest.json"
VOCABULARY = "vocabulary/atlas.yaml"
FILE_INDEX = "files.jsonl"
BATCH = 500
# A row's JSON columns that hold the JSON value null, listed under this key in its line.
# Without it they could not be told from columns that hold nothing, which are written
# as null too; and a row must go back as it was.
JSON_NULL = "_json_null"


def table_path(name: str) -> str:
    return f"tables/{name}.jsonl"


def file_path(key: str) -> str:
    return f"files/{key}"


@lru_cache
def schema_revision() -> str:
    """The migration this code expects the database to be at."""
    config = Config(str(REPO_ROOT / "backend" / "alembic.ini"))
    return ScriptDirectory.from_config(config).get_current_head() or ""


@dataclass
class Written:
    """What one archive holds. Counts only."""

    tables: dict[str, int] = field(default_factory=dict)
    # Of those rows, how many the owner had deleted, for the tables that keep such rows.
    deleted: dict[str, int] = field(default_factory=dict)
    files: int = 0
    # Files a row names that object storage does not hold, such as an upload never finished.
    files_missing: int = 0
    file_bytes: int = 0

    def table_entries(self) -> dict[str, dict[str, Any]]:
        """What the manifest says of each table: its rows, and its flags if it has any."""
        entries: dict[str, dict[str, Any]] = {}
        for name, count in self.tables.items():
            entry: dict[str, Any] = {"rows": count}
            if name in self.deleted:
                entry["deleted_rows"] = self.deleted[name]
            if name in FLAGS:
                entry["flags"] = list(FLAGS[name])
            entries[name] = entry
        return entries

    def counts(self) -> dict[str, Any]:
        return {
            "tables": self.tables,
            "deleted": self.deleted,
            "files": self.files,
            "files_missing": self.files_missing,
            "file_bytes": self.file_bytes,
        }


def rows(session: Session, table: Table) -> Any:
    """Every row of one table, oldest first, as dictionaries ready for JSON."""
    columns = exported_columns(table)
    model = model_of(table)
    names = [name for name, _ in columns]
    json_names = [name for name in names if isinstance(table.c[name].type, JSONB)]
    statement = select(
        *(attribute for _, attribute in columns),
        *(func.jsonb_typeof(table.c[name]) == "null" for name in json_names),
    ).order_by(model.id)
    # The whole table: deleted rows, the runs of trials and derived items included.
    statement = all_rows(with_trials(with_derived(statement)))
    for row in session.execute(statement.execution_options(yield_per=BATCH)):
        line = {name: codec.encode(value) for name, value in zip(names, row, strict=False)}
        json_null = [
            name for name, is_null in zip(json_names, row[len(names) :], strict=True) if is_null
        ]
        if json_null:
            line[JSON_NULL] = json_null
        yield line


def count(session: Session, table: Table, *where: ColumnElement[bool]) -> int:
    """How many rows of one table there are, deleted rows and all."""
    statement = select(func.count()).select_from(model_of(table)).where(*where)
    return session.scalar(all_rows(with_trials(with_derived(statement)))) or 0


def write_full(
    session: Session, user_id: uuid.UUID, blobs: BlobStore, path: Path, workdir: Path
) -> Written:
    """Write the archive to `path`. `workdir` holds one file at a time on its way in."""
    written = Written()
    keys: set[str] = set()
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for table in exported_tables():
            keeps_deleted = SOFT_DELETED_ROWS in FLAGS.get(table.name, ())
            count = deleted = 0
            with archive.open(table_path(table.name), "w") as out:
                for row in rows(session, table):
                    for column in FILE_KEYS.get(table.name, ()):
                        if row[column]:
                            keys.add(row[column])
                    out.write(json.dumps(row, ensure_ascii=False).encode() + b"\n")
                    count += 1
                    deleted += keeps_deleted and row["deleted_at"] is not None
            written.tables[table.name] = count
            if keeps_deleted:
                written.deleted[table.name] = deleted

        index: list[dict[str, Any]] = []
        scratch = workdir / "file"
        for key in sorted(keys):
            info = blobs.head(key)
            if info is None:
                written.files_missing += 1
                continue
            blobs.download_to(key, scratch)
            # Recordings are compressed already: stored as they are.
            archive.write(scratch, file_path(key), compress_type=zipfile.ZIP_STORED)
            size = scratch.stat().st_size
            index.append({"key": key, "content_type": info.content_type, "bytes": size})
            written.files += 1
            written.file_bytes += size
        scratch.unlink(missing_ok=True)
        archive.writestr(FILE_INDEX, "".join(json.dumps(line) + "\n" for line in index))

        vocabulary = REPO_ROOT / "ontology" / "atlas.yaml"
        if vocabulary.exists():
            archive.write(vocabulary, VOCABULARY)
        manifest = {
            "format": FORMAT,
            "format_version": FORMAT_VERSION,
            "kind": "full",
            "exported_at": datetime.datetime.now(datetime.UTC).isoformat(),
            "schema_revision": schema_revision(),
            "vocabulary_version": VOCABULARY_VERSION,
            "user_id": str(user_id),
            "tables": written.table_entries(),
            "flags": FLAG_MEANINGS,
            "not_exported": NOT_EXPORTED,
            "files": {
                "count": written.files,
                "missing": written.files_missing,
                "bytes": written.file_bytes,
            },
        }
        archive.writestr(MANIFEST, json.dumps(manifest, indent=2) + "\n")
    return written
