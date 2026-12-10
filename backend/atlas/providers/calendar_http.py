"""Reads a calendar file from the address the owner gave: one GET, nothing else.

The address is the owner's secret and is never logged. Because the address comes
from outside, the fetcher refuses anything that is not public: only https, only the
usual port, no address that resolves to this machine or a private network, and no
redirect is followed. The name is looked up once, and the connection goes to the
address that was checked, so a name cannot answer one way for the check and another
for the read.
"""

import ipaddress
import socket
import time
from collections.abc import Callable
from urllib.parse import urlsplit, urlunsplit

import httpx

from atlas.providers.base import CalendarFetchFailed

MAX_BYTES = 5_000_000
TIMEOUT_SECONDS = 15.0
# The longest a whole read may take, however steadily the bytes keep arriving.
TOTAL_SECONDS = 60.0

Address = ipaddress.IPv4Address | ipaddress.IPv6Address
Resolver = Callable[[str], list[str]]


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


def _lookup(host: str) -> list[str]:
    try:
        found = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as error:
        raise CalendarFetchFailed("calendar_not_reachable") from error
    return [str(sockaddr[0]) for *_, sockaddr in found]


def public_address(host: str, resolve: Resolver = _lookup) -> Address:
    """The address to connect to: the host's first, once every address it answers
    with is a public one."""
    found = [ipaddress.ip_address(one) for one in resolve(host)]
    if not found:
        raise CalendarFetchFailed("calendar_not_reachable")
    for address in found:
        # An IPv4 address written inside an IPv6 one is judged as the IPv4 address.
        inner = address.ipv4_mapped if isinstance(address, ipaddress.IPv6Address) else None
        if not (inner or address).is_global:
            raise CalendarFetchFailed("calendar_address_not_public")
    return found[0]


class HttpCalendarFetcher:
    def __init__(
        self, transport: httpx.BaseTransport | None = None, resolve: Resolver | None = None
    ) -> None:
        # Both are given only by tests, which then answer without any network.
        self._transport = transport
        self._resolve = resolve or _lookup

    def fetch(self, url: str) -> bytes:
        host = public_host(url)
        address = public_address(host, self._resolve)
        # The request goes to the checked address; the name still travels in the Host
        # header and is the name the certificate must be for.
        literal = f"[{address}]" if address.version == 6 else str(address)
        target = urlunsplit(urlsplit(url)._replace(netloc=literal))
        named = f"[{host}]" if ":" in host else host
        deadline = time.monotonic() + TOTAL_SECONDS
        try:
            with (
                httpx.Client(
                    timeout=TIMEOUT_SECONDS, follow_redirects=False, transport=self._transport
                ) as client,
                client.stream(
                    "GET",
                    target,
                    headers={"Accept": "text/calendar", "Host": named},
                    extensions={"sni_hostname": host},
                ) as response,
            ):
                if response.status_code != 200:
                    raise CalendarFetchFailed("calendar_not_readable")
                data = bytearray()
                for chunk in response.iter_bytes():
                    data += chunk
                    if len(data) > MAX_BYTES:
                        raise CalendarFetchFailed("calendar_too_large")
                    if time.monotonic() > deadline:
                        raise CalendarFetchFailed("calendar_not_reachable")
                return bytes(data)
        except httpx.HTTPError as error:
            raise CalendarFetchFailed("calendar_not_reachable") from error
