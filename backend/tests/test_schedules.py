"""Schedules and the scheduled backup (M28-T1, T5; plan v2 sections 5 and 11). Invented
data only. No backup command of the real set-up is run here: each test gives its own."""

import datetime
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from atlas.db.models import Job, Schedule
from atlas.db.session import anonymous_session, user_session
from atlas.pipeline import queue
from atlas.providers.base import Providers
from atlas.schedule import backup, cron, scheduler
from atlas.settings import get_settings
from tests.conftest import run_pipeline

API = "/api/v1"
UTC = datetime.UTC


def _at(year: int, month: int, day: int, hour: int, minute: int) -> datetime.datetime:
    return datetime.datetime(year, month, day, hour, minute, tzinfo=UTC)


def _due(session: Session, kind: str, ago: datetime.timedelta) -> Schedule:
    """Make one schedule due `ago` ago, and switch it on."""
    row = scheduler.get(session, kind)
    row.enabled = True
    row.next_run_at = datetime.datetime.now(UTC) - ago
    session.flush()
    return row


def _jobs(session: Session, action: str) -> list[Job]:
    return list(
        session.scalars(
            select(Job).where(Job.stage == queue.ITEM_STAGE, Job.payload["action"].astext == action)
        )
    )


# --- Reading a cron line ----------------------------------------------------------


def test_a_cron_line_names_its_next_moment() -> None:
    # 2026-01-07 is a Wednesday.
    wednesday = _at(2026, 1, 7, 12, 0)
    assert cron.next_after("0 6 * * 1", wednesday) == _at(2026, 1, 12, 6, 0)
    assert cron.next_after("0 6 1 * *", wednesday) == _at(2026, 2, 1, 6, 0)
    assert cron.next_after("15 3 * * *", wednesday) == _at(2026, 1, 8, 3, 15)
    assert cron.next_after("*/15 * * * *", wednesday) == _at(2026, 1, 7, 12, 15)
    # Sunday is 0 and 7.
    assert cron.next_after("0 0 * * 7", wednesday) == cron.next_after("0 0 * * 0", wednesday)
    assert cron.next_after("0 0 * * 0", wednesday) == _at(2026, 1, 11, 0, 0)
    # With both a day of the month and a day of the week, either is enough.
    assert cron.next_after("0 0 20 * 5", wednesday) == _at(2026, 1, 9, 0, 0)
    # A step is not a narrowing: every other day of the month, and only on a Monday.
    assert cron.next_after("0 0 */2 * 1", wednesday) == _at(2026, 1, 19, 0, 0)
    # The moment itself is not "after" it.
    assert cron.next_after("0 12 * * *", wednesday) == _at(2026, 1, 8, 12, 0)
    # The 29th of February waits for a leap year.
    assert cron.next_after("0 0 29 2 *", wednesday) == _at(2028, 2, 29, 0, 0)


@pytest.mark.parametrize(
    "line",
    ["", "0 6 * *", "0 6 * * * *", "60 6 * * *", "0 24 * * *", "a b c d e", "0 6 0 * *",
     "5-1 * * * *", "*/0 * * * *", "0 0 31 2 *"],
)  # fmt: skip
def test_a_line_that_cannot_be_read_is_refused(line: str) -> None:
    with pytest.raises(cron.CronError):
        cron.next_after(line, _at(2026, 1, 7, 12, 0))


# --- The table --------------------------------------------------------------------


def test_the_schedules_are_made_once_and_the_backup_starts_off(
    db: Session, user_id: uuid.UUID
) -> None:
    scheduler.ensure(db, user_id)
    scheduler.ensure(db, user_id)

    rows = scheduler.listing(db)

    assert [(row.job_kind, row.enabled) for row in rows] == [
        ("weekly_review", True),
        ("monthly_review", True),
        ("backup", False),
    ]
    now = datetime.datetime.now(UTC)
    assert all(row.next_run_at > now and row.last_run_at is None for row in rows)


def test_one_owner_cannot_see_anothers_schedules(
    user_id: uuid.UUID, other_user_id: uuid.UUID
) -> None:
    with user_session(user_id) as session:
        scheduler.ensure(session, user_id)
    with user_session(other_user_id) as session:
        assert scheduler.listing(session) == []
    with anonymous_session() as session:
        assert session.scalars(select(Schedule)).all() == []


# --- The worker's look ------------------------------------------------------------


def test_a_due_schedule_queues_its_job_once_and_moves_on(user_id: uuid.UUID) -> None:
    with user_session(user_id) as session:
        scheduler.ensure(session, user_id)
        _due(session, "weekly_review", datetime.timedelta(minutes=5))

    assert scheduler.tick() >= 1
    scheduler.tick()

    with user_session(user_id) as session:
        (job,) = _jobs(session, "insight")
        assert job.payload == {"action": "insight", "kind": "weekly_review"}
        row = scheduler.get(session, "weekly_review")
        now = datetime.datetime.now(UTC)
        assert row.next_run_at > now
        assert row.next_run_at == cron.next_after(row.cron, row.last_run_at)  # type: ignore[arg-type]


def test_a_time_missed_many_times_over_runs_once(user_id: uuid.UUID) -> None:
    """The catch-up rule: never in a burst."""
    with user_session(user_id) as session:
        scheduler.ensure(session, user_id)
        # A daily line, due ninety days ago: ninety missed times.
        row = _due(session, "weekly_review", datetime.timedelta(days=90))
        row.cron = "0 6 * * *"

    for _ in range(3):
        scheduler.tick()

    with user_session(user_id) as session:
        assert len(_jobs(session, "insight")) == 1
        assert scheduler.get(session, "weekly_review").next_run_at > datetime.datetime.now(UTC)


def test_a_schedule_that_is_off_is_not_run(user_id: uuid.UUID) -> None:
    with user_session(user_id) as session:
        scheduler.ensure(session, user_id)
        _due(session, "monthly_review", datetime.timedelta(days=2)).enabled = False

    scheduler.tick()

    with user_session(user_id) as session:
        assert _jobs(session, "insight") == []


def test_two_looks_at_the_same_due_schedule_queue_one_job(user_id: uuid.UUID) -> None:
    """Two workers both read the schedule as due; the second finds it moved on."""
    with user_session(user_id) as session:
        scheduler.ensure(session, user_id)
        schedule_id = _due(session, "weekly_review", datetime.timedelta(minutes=5)).id

    with user_session(user_id) as session:
        first = scheduler.run_due(session, schedule_id)
    with user_session(user_id) as session:
        second = scheduler.run_due(session, schedule_id)

    assert (first, second) == (True, False)


def test_a_job_already_waiting_is_not_queued_again(user_id: uuid.UUID) -> None:
    with user_session(user_id) as session:
        scheduler.ensure(session, user_id)
        queue.enqueue_item(session, user_id, scheduler.payload_for("weekly_review"))
        schedule_id = _due(session, "weekly_review", datetime.timedelta(minutes=5)).id

    with user_session(user_id) as session:
        assert scheduler.run_due(session, schedule_id) is False
        assert len(_jobs(session, "insight")) == 1
        # It still moved on: the waiting job is this time's run.
        assert scheduler.get(session, "weekly_review").next_run_at > datetime.datetime.now(UTC)


def test_the_way_across_owners_tells_only_which_schedules_are_due(user_id: uuid.UUID) -> None:
    with user_session(user_id) as session:
        scheduler.ensure(session, user_id)
        schedule_id = _due(session, "weekly_review", datetime.timedelta(minutes=5)).id

    with anonymous_session() as session:
        due = session.execute(text("SELECT * FROM atlas_due_schedules(500)")).mappings().all()

    mine = [row for row in due if row["schedule_id"] == schedule_id]
    assert [dict(row) for row in mine] == [{"schedule_id": schedule_id, "user_id": user_id}]


# --- The owner's switches ---------------------------------------------------------


def test_the_owner_reads_and_changes_their_schedules(signed_in: TestClient) -> None:
    listed = signed_in.get(f"{API}/schedules")
    assert listed.status_code == 200
    assert [s["job_kind"] for s in listed.json()["schedules"]] == [
        "weekly_review",
        "monthly_review",
        "backup",
    ]

    off = signed_in.patch(f"{API}/schedules/weekly_review", json={"enabled": False})
    assert off.status_code == 200 and off.json()["enabled"] is False
    moved = signed_in.patch(f"{API}/schedules/weekly_review", json={"cron": "30 7 * * 0"})
    assert moved.status_code == 200
    assert moved.json()["cron"] == "30 7 * * 0"
    at = datetime.datetime.fromisoformat(moved.json()["next_run_at"])
    assert (at.weekday(), at.hour, at.minute) == (6, 7, 30)

    assert signed_in.patch(f"{API}/schedules/weekly_review", json={}).status_code == 422
    bad = signed_in.patch(f"{API}/schedules/weekly_review", json={"cron": "every monday"})
    assert (bad.status_code, bad.json()["error"]["code"]) == (422, "cron_invalid")
    assert signed_in.patch(f"{API}/schedules/nothing", json={"enabled": True}).status_code == 422


def test_switching_a_schedule_on_does_not_run_what_was_missed_while_off(
    signed_in: TestClient, account: tuple[uuid.UUID, str]
) -> None:
    signed_in.get(f"{API}/schedules")
    with user_session(account[0]) as session:
        session.execute(
            update(Schedule)
            .where(Schedule.job_kind == "backup")
            .values(next_run_at=datetime.datetime.now(UTC) - datetime.timedelta(days=30))
        )

    on = signed_in.patch(f"{API}/schedules/backup", json={"enabled": True})

    assert datetime.datetime.fromisoformat(on.json()["next_run_at"]) > datetime.datetime.now(UTC)
    scheduler.tick()
    with user_session(account[0]) as session:
        assert _jobs(session, scheduler.BACKUP_ACTION) == []


def test_schedules_need_a_signed_in_owner(client: TestClient) -> None:
    assert client.get(f"{API}/schedules").status_code == 401


# --- The backup -------------------------------------------------------------------


def _command(path: Path, code: int = 0) -> str:
    """A command that leaves a mark and ends with `code`."""
    script = f"import pathlib, sys; pathlib.Path({str(path)!r}).write_text('ran'); sys.exit({code})"
    return f"{sys.executable} -c {script!r}"


def test_the_backup_runs_the_command_it_is_given(tmp_path: Path) -> None:
    mark = tmp_path / "mark"
    settings = get_settings().model_copy(update={"backup_command": _command(mark)})

    backup.run(settings, root=tmp_path)

    assert mark.read_text() == "ran"


def test_a_backup_that_fails_says_so_with_a_code(tmp_path: Path) -> None:
    settings = get_settings().model_copy(
        update={"backup_command": _command(tmp_path / "mark", code=3)}
    )
    with pytest.raises(backup.BackupFailed) as failed:
        backup.run(settings, root=tmp_path)
    assert (failed.value.code, failed.value.retryable) == (backup.FAILED, True)

    missing = get_settings().model_copy(
        update={"backup_command": str(tmp_path / "no-such-command")}
    )
    with pytest.raises(backup.BackupFailed) as absent:
        backup.run(missing, root=tmp_path)
    assert (absent.value.code, absent.value.retryable) == (backup.NOT_CONFIGURED, False)


def test_outside_development_there_is_no_backup_command_until_one_is_given() -> None:
    settings = get_settings().model_copy(update={"backup_command": "", "environment": "production"})
    assert backup.command(settings) is None
    with pytest.raises(backup.BackupFailed) as failed:
        backup.run(settings)
    assert failed.value.code == backup.NOT_CONFIGURED


def test_a_scheduled_backup_is_queued_and_run_by_the_worker(
    user_id: uuid.UUID, providers: Providers, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[bool] = []
    monkeypatch.setattr(backup, "run", lambda settings: ran.append(True))
    with user_session(user_id) as session:
        scheduler.ensure(session, user_id)
        _due(session, "backup", datetime.timedelta(minutes=5))

    scheduler.tick()
    run_pipeline(providers)

    assert ran == [True]
    with user_session(user_id) as session:
        (job,) = _jobs(session, scheduler.BACKUP_ACTION)
        assert (job.status, job.error) == ("succeeded", None)


def test_a_backup_with_no_command_fails_once_and_is_not_tried_again(
    user_id: uuid.UUID, providers: Providers, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(settings: object) -> None:
        raise backup.BackupFailed(backup.NOT_CONFIGURED)

    monkeypatch.setattr(backup, "run", refuse)
    with user_session(user_id) as session:
        queue.enqueue_item(session, user_id, scheduler.payload_for("backup"))

    run_pipeline(providers)

    with user_session(user_id) as session:
        (job,) = _jobs(session, scheduler.BACKUP_ACTION)
        assert (job.status, job.error, job.attempts) == ("failed", backup.NOT_CONFIGURED, 1)


def test_one_schedule_that_cannot_be_run_does_not_hold_back_the_others(
    user_id: uuid.UUID, other_user_id: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    for owner in (user_id, other_user_id):
        with user_session(owner) as session:
            scheduler.ensure(session, owner)
            _due(session, "weekly_review", datetime.timedelta(minutes=5))
    real = scheduler.run_due

    def failing(session: Session, schedule_id: uuid.UUID) -> bool:
        row = session.get(Schedule, schedule_id)
        if row is not None and row.user_id == user_id:
            raise RuntimeError("an invented fault")
        return real(session, schedule_id)

    monkeypatch.setattr(scheduler, "run_due", failing)

    scheduler.tick()

    with user_session(other_user_id) as session:
        assert len(_jobs(session, "insight")) == 1
    with user_session(user_id) as session:
        assert _jobs(session, "insight") == []
