"""A data export from claude.ai: its `conversations.json`.

The path may be the file itself, the folder that holds it, or the export's `.zip`.
The file is a list of conversations, each with `uuid`, `name`, `created_at` and
`chat_messages`; a message has a `sender` (`human` or `assistant`) and its `text`,
or `content` blocks of type `text`.

Each conversation becomes one `archive` source, dated when the conversation began.
Only the owner's own messages are kept, one paragraph or more each: what the
assistant wrote is never stored and never becomes evidence (rule 13). Attachments
and files are left out. A conversation with no words of the owner's is left out and
reported by its id, never by its name.

The layout was written down from knowledge of the export, not from the owner's own
export, which Claude Code does not read. A conversation that does not fit it is
reported as malformed and the rest are still imported.
"""

import json
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from atlas.domain.generated.vocabulary import SourceKind
from atlas.importers.base import EMPTY, MALFORMED, NO_DATE, TITLE_CHARS, Item, Skipped, parse_when

FILE_NAME = "conversations.json"
OWNER = "human"


class NotAnExport(ValueError):
    """The path holds no readable `conversations.json`. Safe to show."""


def _load(path: Path) -> Any:
    try:
        if path.is_dir():
            return json.loads((path / FILE_NAME).read_text(encoding="utf-8"))
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as archive:
                inside = [n for n in archive.namelist() if Path(n).name == FILE_NAME]
                if not inside:
                    raise NotAnExport(f"no {FILE_NAME} in the archive")
                return json.loads(archive.read(inside[0]).decode("utf-8"))
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise NotAnExport(f"no {FILE_NAME} found") from error
    except (json.JSONDecodeError, UnicodeDecodeError, zipfile.BadZipFile) as error:
        raise NotAnExport(f"{FILE_NAME} could not be read") from error


def _words(message: dict[str, Any]) -> str:
    text = message.get("text")
    if isinstance(text, str) and text.strip():
        return text.strip()
    blocks = message.get("content")
    parts = [
        block["text"].strip()
        for block in (blocks if isinstance(blocks, list) else [])
        if isinstance(block, dict)
        and block.get("type") == "text"
        and isinstance(block.get("text"), str)
        and block["text"].strip()
    ]
    return "\n\n".join(parts)


def read(path: Path) -> Iterator[Item | Skipped]:
    conversations = _load(path)
    if not isinstance(conversations, list):
        raise NotAnExport(f"{FILE_NAME} is not a list of conversations")
    for position, conversation in enumerate(conversations):
        if not isinstance(conversation, dict) or not isinstance(
            conversation.get("chat_messages"), list
        ):
            yield Skipped(f"conversation {position + 1}", MALFORMED)
            continue
        key = str(conversation.get("uuid") or f"conversation {position + 1}")
        said = [
            _words(message)
            for message in conversation["chat_messages"]
            if isinstance(message, dict) and message.get("sender") == OWNER
        ]
        text = "\n\n".join(part for part in said if part)
        if not text:
            yield Skipped(key, EMPTY)
            continue
        created = conversation.get("created_at")
        when = parse_when(created.replace("Z", "+00:00")) if isinstance(created, str) else None
        if when is None:
            yield Skipped(key, NO_DATE)
            continue
        name = conversation.get("name")
        title = name.strip() if isinstance(name, str) and name.strip() else ""
        title = title or f"Conversation of {when.date().isoformat()}"
        yield Item(key, title[:TITLE_CHARS], when, SourceKind.ARCHIVE, text=text)
