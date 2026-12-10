"""The owner's own calendar, read-only (M23-T3). Invented calendars; no network."""

import datetime
import time
import uuid
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from atlas.calendar import feeds, ics
from atlas.db.models import CalendarFeed, CalendarItem, Job
from atlas.db.session import user_session
from atlas.providers.base import CalendarFetchFailed, Providers
from atlas.providers.calendar_http import HttpCalendarFetcher, public_host
from atlas.providers.fakes import FakeCalendarFetcher, invented_calendar
from tests.conftest import run_pipeline

API = "/api/v1"
UTC = datetime.UTC
ADDRESS = "https://calendar.invalid/private/an-invented-key/basic.ics"
SINCE = datetime.datetime(2027, 1, 1, tzinfo=UTC)
UNTIL = datetime.datetime(2027, 7, 1, tzinfo=UTC)


def _calendar(*events: str) -> bytes:
    body = "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", *events, "END:VCALENDAR", ""])
    return body.encode()


def _event(*lines: str) -> str:
    return "\r\n".join(["BEGIN:VEVENT", *lines, "END:VEVENT"])


def _read(*events: str) -> list[ics.Occasion]:
    return ics.read(_calendar(*events), SINCE, UNTIL)


# --- Reading a calendar file ---


def test_an_occasion_has_its_start_its_end_and_its_title() -> None:
    (found,) = _read(
        _event(
            "UID:a",
            "DTSTART:20270210T090000Z",
            "DTEND:20270210T100000Z",
            "SUMMARY:Coffee\\, with a made-up\\nfriend",
            "DESCRIPTION:Never kept",
            "LOCATION:Nowhere",
        )
    )
    assert found.starts_at == datetime.datetime(2027, 2, 10, 9, tzinfo=UTC)
    assert found.ends_at == datetime.datetime(2027, 2, 10, 10, tzinfo=UTC)
    assert found.title == "Coffee, with a made-up friend"
    assert not found.all_day


def test_a_time_in_a_named_zone_and_a_folded_line_are_read() -> None:
    (found,) = _read(
        _event(
            "UID:a",
            "DTSTART;TZID=Europe/Stockholm:20270210T090000",
            "DURATION:PT90M",
            "SUMMARY:A long title that the calendar has fol",
            " ded over two lines",
        )
    )
    assert found.starts_at == datetime.datetime(2027, 2, 10, 8, tzinfo=UTC)
    assert found.ends_at == datetime.datetime(2027, 2, 10, 9, 30, tzinfo=UTC)
    assert found.title == "A long title that the calendar has folded over two lines"


def test_a_whole_day_is_kept_as_a_day() -> None:
    (found,) = _read(_event("UID:a", "DTSTART;VALUE=DATE:20270314", "SUMMARY:A day out"))
    assert found.all_day and found.starts_at == datetime.datetime(2027, 3, 14, tzinfo=UTC)
    assert found.ends_at is None


def test_a_repeating_occasion_is_laid_out_without_its_exceptions() -> None:
    found = _read(
        _event(
            "UID:class",
            "DTSTART:20270104T180000Z",
            "DTEND:20270104T190000Z",
            "RRULE:FREQ=WEEKLY;UNTIL=20270201",
            "EXDATE:20270111T180000Z",
            "SUMMARY:A class",
        ),
        # One date of it was moved: it stands in for the date the rule gives.
        _event(
            "UID:class",
            "RECURRENCE-ID:20270118T180000Z",
            "DTSTART:20270119T170000Z",
            "SUMMARY:A class, moved",
        ),
    )
    assert [(o.starts_at.day, o.starts_at.hour, o.title) for o in found] == [
        (4, 18, "A class"),
        (19, 17, "A class, moved"),
        (25, 18, "A class"),
        (1, 18, "A class"),
    ]


def test_an_endless_repetition_stops_at_the_window() -> None:
    found = _read(_event("UID:a", "DTSTART:20200101T080000Z", "RRULE:FREQ=DAILY", "SUMMARY:x"))
    assert len(found) == (UNTIL - SINCE).days
    assert found[0].starts_at >= SINCE and found[-1].starts_at < UNTIL


def test_cancelled_undated_and_out_of_window_occasions_are_left_out() -> None:
    assert (
        _read(
            _event("UID:a", "DTSTART:20270210T090000Z", "STATUS:CANCELLED", "SUMMARY:x"),
            _event("UID:b", "SUMMARY:no date"),
            _event("UID:c", "DTSTART:not-a-date", "SUMMARY:x"),
            _event("UID:d", "DTSTART:20300101T090000Z", "SUMMARY:far"),
            _event("UID:e", "DTSTART:20270210T090000Z", "RRULE:FREQ=NONSENSE", "SUMMARY:x"),
        )
        == []
    )


def test_an_alarm_inside_an_occasion_does_not_change_it() -> None:
    (found,) = _read(
        _event(
            "UID:a",
            "DTSTART:20270210T090000Z",
            "SUMMARY:The occasion",
            "BEGIN:VALARM",
            "TRIGGER:-PT15M",
            "SUMMARY:The alarm",
            "END:VALARM",
        )
    )
    assert found.title == "The occasion"


@pytest.mark.parametrize("data", [b"", b"<html>Sign in</html>", b"BEGIN:VEVENT\r\nEND:VEVENT\r\n"])
def test_what_is_not_a_calendar_is_refused(data: bytes) -> None:
    with pytest.raises(ics.NotACalendar):
        ics.read(data, SINCE, UNTIL)


# --- Fetching ---


@pytest.mark.parametrize(
    "url",
    [
        "http://calendar.invalid/a.ics",
        "https://user:secret@calendar.invalid/a.ics",
        "https://calendar.invalid:8443/a.ics",
        "https:///a.ics",
        "file:///etc/hosts",
        "https://calendar.invalid:port/a.ics",
    ],
)
def test_the_fetcher_reads_only_plain_https_addresses(url: str) -> None:
    with pytest.raises(CalendarFetchFailed) as refused:
        public_host(url)
    assert refused.value.code == "calendar_address_invalid"


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "10.0.0.8", "169.254.169.254", "[::1]"])
def test_the_fetcher_refuses_an_address_that_is_not_public(host: str) -> None:
    with pytest.raises(CalendarFetchFailed) as refused:
        HttpCalendarFetcher().fetch(f"https://{host}/a.ics")
    assert refused.value.code == "calendar_address_not_public"


# An address that counts as public; no test connects to it.
PUBLIC = "93.184.216.34"


def _public(host: str) -> list[str]:
    return [PUBLIC]


def test_the_fetcher_connects_to_the_address_it_checked() -> None:
    """The name is looked up once. A second lookup at connection time could answer
    with an address inside the network that the check never saw."""
    asked: list[str] = []
    seen: list[httpx.Request] = []

    def resolve(host: str) -> list[str]:
        asked.append(host)
        return [PUBLIC]

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=invented_calendar())

    fetcher = HttpCalendarFetcher(transport=httpx.MockTransport(answer), resolve=resolve)
    assert fetcher.fetch(ADDRESS).startswith(b"BEGIN:VCALENDAR")
    assert asked == ["calendar.invalid"]
    (request,) = seen
    assert request.url.host == PUBLIC
    assert request.url.path == "/private/an-invented-key/basic.ics"
    # The name is still what the server is asked for and what its certificate must match.
    assert request.headers["host"] == "calendar.invalid"
    assert request.extensions["sni_hostname"] == "calendar.invalid"


@pytest.mark.parametrize(
    "addresses",
    [[PUBLIC, "10.0.0.8"], ["::ffff:127.0.0.1"], ["::ffff:10.0.0.8"], ["fe80::1"], []],
)
def test_a_name_with_any_address_that_is_not_public_is_not_read(addresses: list[str]) -> None:
    def never(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no request may be made")

    fetcher = HttpCalendarFetcher(
        transport=httpx.MockTransport(never), resolve=lambda host: addresses
    )
    with pytest.raises(CalendarFetchFailed) as refused:
        fetcher.fetch(ADDRESS)
    expected = "calendar_address_not_public" if addresses else "calendar_not_reachable"
    assert refused.value.code == expected


def test_a_calendar_that_keeps_trickling_is_given_up_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each read arrives in time, so no read times out; the whole fetch still ends."""
    now = [0.0]
    sent = [0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])

    class Trickle(httpx.SyncByteStream):
        def __iter__(self) -> Any:
            while sent[0] < 1000:
                sent[0] += 1
                now[0] += 10.0
                yield b"x"

    fetcher = HttpCalendarFetcher(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, stream=Trickle())),
        resolve=_public,
    )
    with pytest.raises(CalendarFetchFailed) as refused:
        fetcher.fetch(ADDRESS)
    assert refused.value.code == "calendar_not_reachable"
    assert sent[0] < 1000


def test_the_fetcher_makes_one_get_and_follows_no_redirect() -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/moved.ics":
            return httpx.Response(302, headers={"Location": "https://127.0.0.1/a.ics"})
        if request.url.path == "/huge.ics":
            return httpx.Response(200, content=b"x" * 5_000_001)
        return httpx.Response(200, content=invented_calendar())

    fetcher = HttpCalendarFetcher(transport=httpx.MockTransport(answer), resolve=_public)
    assert fetcher.fetch(ADDRESS).startswith(b"BEGIN:VCALENDAR")
    assert [request.method for request in seen] == ["GET"]
    for path, code in (
        ("/moved.ics", "calendar_not_readable"),
        ("/huge.ics", "calendar_too_large"),
    ):
        with pytest.raises(CalendarFetchFailed) as refused:
            fetcher.fetch(f"https://calendar.invalid{path}")
        assert refused.value.code == code
    assert len(seen) == 3


# --- Feeds, the worker and the timeline ---


def _with_calendar(providers: Providers, fetcher: FakeCalendarFetcher) -> FakeCalendarFetcher:
    object.__setattr__(providers, "calendar", fetcher)
    return fetcher


def _add(client: TestClient, url: str = ADDRESS, name: str = "Mine") -> Any:
    made = client.post(f"{API}/calendar-feeds", json={"url": url, "name": name})
    assert made.status_code == 201, made.json()["error"]["code"]
    return made.json()


def _feeds(client: TestClient) -> list[dict[str, Any]]:
    listed: list[dict[str, Any]] = client.get(f"{API}/calendar-feeds").json()["feeds"]
    return listed


def test_calendar_feeds_need_sign_in(client: TestClient) -> None:
    assert client.get(f"{API}/calendar-feeds").status_code == 401


def test_a_feed_is_read_by_the_worker_and_its_address_is_never_sent_back(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    fetcher = _with_calendar(providers, FakeCalendarFetcher())
    made = _add(signed_in, "webcal://calendar.invalid/private/an-invented-key/basic.ics")
    assert made["status"] == "waiting" and made["host"] == "calendar.invalid"
    assert "an-invented-key" not in signed_in.get(f"{API}/calendar-feeds").text
    run_pipeline(providers)
    assert fetcher.fetched == [ADDRESS]
    (feed,) = _feeds(signed_in)
    assert feed["status"] == "ok" and feed["error"] is None and feed["last_fetched_at"]
    with user_session(account[0]) as session:
        titles = set(session.scalars(select(CalendarItem.title)))
        payloads = list(session.scalars(select(Job.payload)))
    assert titles == {"An invented appointment", "An invented day out", "An invented class"}
    # The job names the feed, never its address.
    assert all(
        "url" not in payload and "calendar.invalid" not in str(payload) for payload in payloads
    )


def test_reading_again_replaces_what_was_read(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    now = datetime.datetime.now(UTC)
    stamp = (now - datetime.timedelta(days=2)).strftime("%Y%m%dT%H%M%SZ")
    first = _calendar(
        _event("UID:a", f"DTSTART:{stamp}", "SUMMARY:Kept"),
        _event("UID:b", f"DTSTART:{stamp}", "SUMMARY:Later removed"),
    )
    fetcher = _with_calendar(providers, FakeCalendarFetcher(pages={ADDRESS: first}))
    feed = _add(signed_in)
    run_pipeline(providers)
    fetcher.pages[ADDRESS] = _calendar(_event("UID:a", f"DTSTART:{stamp}", "SUMMARY:Renamed"))
    again = signed_in.post(f"{API}/calendar-feeds/{feed['id']}/refresh")
    assert again.status_code == 202 and again.json()["status"] == "waiting"
    run_pipeline(providers)
    with user_session(account[0]) as session:
        assert list(session.scalars(select(CalendarItem.title))) == ["Renamed"]


@pytest.mark.parametrize(
    ("fetcher", "code"),
    [
        (FakeCalendarFetcher(default=b"<html>Sign in</html>"), "not_a_calendar"),
        (
            FakeCalendarFetcher(fail=CalendarFetchFailed("calendar_not_readable")),
            "calendar_not_readable",
        ),
        (
            FakeCalendarFetcher(fail=CalendarFetchFailed("calendar_address_not_public")),
            "calendar_address_not_public",
        ),
    ],
)
def test_a_calendar_that_cannot_be_read_says_so_with_a_code(
    signed_in: TestClient, providers: Providers, fetcher: FakeCalendarFetcher, code: str
) -> None:
    _with_calendar(providers, fetcher)
    _add(signed_in)
    run_pipeline(providers)
    (feed,) = _feeds(signed_in)
    assert feed["status"] == "failed" and feed["error"] == code


def test_a_failed_read_keeps_what_was_read_before(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    fetcher = _with_calendar(providers, FakeCalendarFetcher())
    feed = _add(signed_in)
    run_pipeline(providers)
    fetcher.fail = CalendarFetchFailed("calendar_not_readable")
    signed_in.post(f"{API}/calendar-feeds/{feed['id']}/refresh")
    run_pipeline(providers)
    assert _feeds(signed_in)[0]["status"] == "failed"
    with user_session(account[0]) as session:
        assert session.scalar(select(func.count()).select_from(CalendarItem)) == 8


def test_addresses_are_checked_and_feeds_are_few(
    signed_in: TestClient, providers: Providers
) -> None:
    for url in ("http://calendar.invalid/a.ics", "calendar.invalid/a.ics", "https://", "ftp://x/a"):
        refused = signed_in.post(f"{API}/calendar-feeds", json={"url": url})
        assert refused.status_code == 422 and refused.json()["error"]["code"] == "address_invalid"
    _add(signed_in)
    twice = signed_in.post(f"{API}/calendar-feeds", json={"url": ADDRESS})
    assert twice.status_code == 409 and twice.json()["error"]["code"] == "feed_exists"
    for number in range(feeds.MAX_FEEDS - 1):
        _add(signed_in, f"https://calendar.invalid/{number}.ics")
    full = signed_in.post(f"{API}/calendar-feeds", json={"url": "https://calendar.invalid/x.ics"})
    assert full.status_code == 409 and full.json()["error"]["code"] == "too_many_feeds"
    assert signed_in.post(f"{API}/calendar-feeds/{uuid.uuid4()}/refresh").status_code == 404


def test_calendar_items_are_on_the_timeline_and_go_with_their_feed(
    signed_in: TestClient, providers: Providers, account: tuple[uuid.UUID, str]
) -> None:
    _with_calendar(providers, FakeCalendarFetcher())
    feed = _add(signed_in)
    run_pipeline(providers)
    entries = signed_in.get(f"{API}/timeline", params={"kinds": "calendar"}).json()["entries"]
    assert {entry["title"] for entry in entries} == {
        "An invented appointment", "An invented day out", "An invented class"
    }  # fmt: skip
    day_out = next(entry for entry in entries if entry["title"] == "An invented day out")
    assert day_out["date_only"] and day_out["at"].endswith(("12:00:00Z", "12:00:00+00:00"))
    appointment = next(entry for entry in entries if entry["title"] == "An invented appointment")
    assert not appointment["date_only"] and appointment["ends_at"] is not None

    assert signed_in.delete(f"{API}/calendar-feeds/{feed['id']}").status_code == 204
    assert signed_in.get(f"{API}/timeline").json()["entries"] == []
    with user_session(account[0]) as session:
        assert session.scalar(select(func.count()).select_from(CalendarItem)) == 0
        assert session.scalar(select(func.count()).select_from(CalendarFeed)) == 0


def test_one_owner_never_sees_anothers_calendar(
    signed_in: TestClient, providers: Providers, other_user_id: uuid.UUID
) -> None:
    _with_calendar(providers, FakeCalendarFetcher())
    _add(signed_in)
    run_pipeline(providers)
    with user_session(other_user_id) as session:
        assert feeds.listing(session) == []
        assert session.scalar(select(func.count()).select_from(CalendarItem)) == 0
