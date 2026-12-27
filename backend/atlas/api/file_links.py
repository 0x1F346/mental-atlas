"""Files for the phone app, through the API (D-181).

A browser on the owner's computer goes straight to object storage with a signed link. A
phone cannot reach that storage, and should not have to: it knows one address, the API's.
So whoever signs in from the app is given links to `/files/{token}` instead.

A link says which file, for what, and until when, and is signed with a key made when the
process starts. It is as short-lived as a storage link and needs no sign-in of its own,
because an audio player cannot send one. A restart ends every link that is out.
"""

import base64
import binascii
import hashlib
import hmac
import json
import secrets
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from atlas.api.errors import FILES_PATH
from atlas.providers.base import BlobInfo, BlobStore

_KEY = secrets.token_bytes(32)


@dataclass(frozen=True)
class FileLink:
    key: str
    use: Literal["get", "put"]
    # What may be put there. A file that is read has its type already.
    content_type: str | None = None


def _signature(body: bytes) -> bytes:
    return hmac.new(_KEY, body, hashlib.sha256).digest()


def _encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def make_link(link: FileLink, ttl_seconds: int) -> str:
    until = int(time.time()) + ttl_seconds
    body = json.dumps([link.key, link.use, link.content_type, until]).encode()
    return f"{FILES_PATH}/{_encode(body)}.{_encode(_signature(body))}"


def read_link(token: str) -> FileLink | None:
    """What the link is for. None when it was not made here, was changed, or is over."""
    body_text, _, signature_text = token.partition(".")
    try:
        body, signature = _decode(body_text), _decode(signature_text)
    except (binascii.Error, ValueError):
        return None
    if not hmac.compare_digest(_signature(body), signature):
        return None
    key, use, content_type, until = json.loads(body)
    if time.time() >= until:
        return None
    return FileLink(key=key, use=use, content_type=content_type)


class BlobsThroughApi:
    """A blob store whose links lead through the API. In every other way the one it wraps."""

    def __init__(self, blobs: BlobStore) -> None:
        self._blobs = blobs

    def signed_upload_url(self, key: str, content_type: str, ttl_seconds: int) -> str:
        return make_link(FileLink(key, "put", content_type), ttl_seconds)

    def signed_download_url(self, key: str, ttl_seconds: int) -> str:
        return make_link(FileLink(key, "get"), ttl_seconds)

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self._blobs.put(key, data, content_type)

    def get(self, key: str) -> bytes:
        return self._blobs.get(key)

    def head(self, key: str) -> BlobInfo | None:
        return self._blobs.head(key)

    def read(self, key: str, start: int, end: int) -> Iterator[bytes]:
        return self._blobs.read(key, start, end)

    def delete(self, key: str) -> None:
        self._blobs.delete(key)

    def download_to(self, key: str, path: Path) -> None:
        self._blobs.download_to(key, path)

    def upload_from(self, path: Path, key: str, content_type: str) -> None:
        self._blobs.upload_from(path, key, content_type)
