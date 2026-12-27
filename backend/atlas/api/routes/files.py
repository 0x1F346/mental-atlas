"""Reading and sending files through the API, for the phone app (D-181)."""

import re
import tempfile
from pathlib import Path

from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from atlas.api.deps import SettingsDep
from atlas.api.errors import ApiError
from atlas.api.file_links import FileLink, read_link
from atlas.providers.registry import get_providers

# Not in the schema: the app is given each address, and never makes one.
router = APIRouter(prefix="/files", tags=["files"], include_in_schema=False)

_RANGE = re.compile(r"bytes=(\d{0,18})-(\d{0,18})")


def _link(token: str, use: str) -> FileLink:
    link = read_link(token)
    if link is None or link.use != use:
        raise ApiError(404, "link_over", "That link is over. Open it again.")
    return link


def _span(asked: str | None, size: int) -> tuple[int, int] | None:
    """The first and last byte asked for. None for the whole file."""
    match = _RANGE.fullmatch(asked.strip()) if asked else None
    if match is None or match.groups() == ("", ""):
        return None
    first, last = match.groups()
    if first:
        start, end = int(first), min(int(last), size - 1) if last else size - 1
    else:
        start, end = max(0, size - int(last)), size - 1
    if start > end:
        raise ApiError(416, "range_not_satisfiable", "The file is not that long.")
    return start, end


@router.get("/{token}")
def read_file(token: str, request: Request) -> Response:
    """The file, or the part of it that was asked for: a player asks for parts."""
    link = _link(token, "get")
    blobs = get_providers().blobs
    info = blobs.head(link.key)
    if info is None:
        raise ApiError(404, "file_not_found", "No such file.")
    span = _span(request.headers.get("range"), info.bytes) if info.bytes else None
    start, end = span or (0, info.bytes - 1)
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(end - start + 1),
        # Shown by the app or saved, never opened as a page of this address.
        "Content-Disposition": "attachment",
        "Content-Security-Policy": "sandbox; default-src 'none'",
    }
    if span:
        headers["Content-Range"] = f"bytes {start}-{end}/{info.bytes}"
    return StreamingResponse(
        blobs.read(link.key, start, end) if info.bytes else iter(()),
        status_code=206 if span else 200,
        media_type=info.content_type or "application/octet-stream",
        headers=headers,
    )


@router.put("/{token}", status_code=204)
async def send_file(token: str, request: Request, settings: SettingsDep) -> None:
    """Takes a file as it comes, to disk and then to storage, never all of it in memory."""
    link = _link(token, "put")
    if request.headers.get("content-type") != link.content_type:
        raise ApiError(415, "wrong_type", "That is not the kind of file this link is for.")
    with tempfile.TemporaryDirectory(prefix="atlas-file-") as folder:
        path = Path(folder) / "file"
        size = 0
        with path.open("wb") as out:
            async for chunk in request.stream():
                size += len(chunk)
                if size > settings.file_max_bytes:
                    raise ApiError(413, "too_large", "That file is too large to send.")
                await run_in_threadpool(out.write, chunk)
        blobs = get_providers().blobs
        await run_in_threadpool(blobs.upload_from, path, link.key, link.content_type or "")
