"""Reads a calendar file from the address the owner gave: one GET, nothing else.

The address is the owner's secret and is never logged. Because the address comes
from outside, the fetcher refuses anything that is not public: only https, only the
usual port, no address that resolves to this machine or a private network, and no
redirect is followed.
"""

import ipaddress
import socket
from urllib.parse import urlsplit

import httpx

from atlas.providers.base import CalendarFetchFailed

MAX_BYTES = 5_000_000
TIMEOUT_SECONDS = 15.0


def public_host(url: str) -> str:
    """The host of an address this app is willing to read, or `CalendarFetchFailed`."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as error:
        raise CalendarFetchFailed("calendar_address_invalid") from error
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise CalendarFetchFailed("calendar_address_invalid")
    if port not in (None, 443):
        raise CalendarFetchFailed("calendar_address_invalid")
    return parts.hostname


def _refuse_private(host: str) -> None:
    try:
        found = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as error:
        raise CalendarFetchFailed("calendar_not_reachable") from error
    for *_, sockaddr in found:
        address = ipaddress.ip_address(sockaddr[0])
        if not address.is_global:
            raise CalendarFetchFailed("calendar_address_not_public")


class HttpCalendarFetcher:
    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        # A transport is given only by tests, which then answer without any network.
        self._transport = transport

    def fetch(self, url: str) -> bytes:
        host = public_host(url)
        if self._transport is None:
            _refuse_private(host)
        try:
            with (
                httpx.Client(
                    timeout=TIMEOUT_SECONDS, follow_redirects=False, transport=self._transport
                ) as client,
                client.stream("GET", url, headers={"Accept": "text/calendar"}) as response,
            ):
                if response.status_code != 200:
                    raise CalendarFetchFailed("calendar_not_readable")
                data = bytearray()
                for chunk in response.iter_bytes():
                    data += chunk
                    if len(data) > MAX_BYTES:
                        raise CalendarFetchFailed("calendar_too_large")
                return bytes(data)
        except httpx.HTTPError as error:
            raise CalendarFetchFailed("calendar_not_reachable") from error
