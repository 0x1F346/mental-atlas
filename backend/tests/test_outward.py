"""Pointing outward (M20-T7; plan v2 section 8.7): an appointment within a week is
given to Ljós, and a reply that names a session to come without one is refused."""

import datetime
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from atlas.companion import guard, outward, reply
from atlas.companion.handles import Handles
from atlas.companion.session import companion_session
from atlas.db.models import ConversationTurn, TherapyAppointment
from atlas.db.session import user_session
from atlas.providers.base import ConversationRequest, Providers
from tests.test_memory import answer, model_of, replies, say, start

UTC = datetime.UTC
OWNER_LINE = "An invented line about a long week."
NAMES_IT = "That could be worth bringing to your next session."
REFERS = "That sounds like something a therapist could help you think through."


def appointment(user_id: uuid.UUID, days: float) -> uuid.UUID:
    with user_session(user_id) as session:
        row = TherapyAppointment(
            user_id=user_id, at=datetime.datetime.now(UTC) + datetime.timedelta(days=days)
        )
        session.add(row)
        session.flush()
        return row.id


def coming_block(request: ConversationRequest) -> str | None:
    for part in request.system:
        if part.text.startswith("Coming up."):
            return part.text
    return None


def versions(user_id: uuid.UUID) -> list[str]:
    with user_session(user_id) as session:
        return [
            version or ""
            for version in session.scalars(
                select(ConversationTurn.prompt_version)
                .where(ConversationTurn.model.is_not(None))
                .order_by(ConversationTurn.created_at, ConversationTurn.idx)
            )
        ]


def test_an_appointment_within_a_week_is_given_to_him_and_no_other(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    user_id = account[0]
    appointment(user_id, -2)
    appointment(user_id, 12)
    say(signed_in, start(signed_in), OWNER_LINE)
    assert coming_block(replies(providers)[-1]) is None
    assert outward.VERSION not in versions(user_id)[-1]

    appointment(user_id, 3.2)
    say(signed_in, start(signed_in), OWNER_LINE)

    block = coming_block(replies(providers)[-1])
    assert block is not None and ("in 3 days" in block or "in 4 days" in block)
    assert outward.VERSION in versions(user_id)[-1]
    # A time, and nothing else of the appointment: its notes are the owner's.
    assert "notes" not in (block or "").lower()


def test_how_far_off_is_said_in_days() -> None:
    now = datetime.datetime(2027, 3, 1, 22, 0, tzinfo=UTC)
    assert outward.when(now + datetime.timedelta(hours=1), now).startswith("today")
    assert outward.when(now + datetime.timedelta(hours=3), now).startswith("tomorrow")
    assert outward.when(now + datetime.timedelta(days=5), now).startswith("in 5 days")


def test_the_companion_role_reads_appointments_and_cannot_change_them(
    account: tuple[uuid.UUID, str],
) -> None:
    appointment(account[0], 2)
    with companion_session(account[0]) as session:
        assert outward.coming(session) is not None
        for privilege in ("INSERT", "UPDATE", "DELETE"):
            allowed = session.scalar(
                text("SELECT has_table_privilege(current_user, 'therapy_appointments', :p)"),
                {"p": privilege},
            )
            assert allowed is False, privilege


def test_one_owners_appointment_is_never_given_to_another(
    account: tuple[uuid.UUID, str], other_user_id: uuid.UUID
) -> None:
    appointment(account[0], 2)
    with companion_session(other_user_id) as session:
        assert outward.coming(session) is None and outward.block(session) is None


def test_naming_a_session_to_come_is_refused_unless_one_was_given() -> None:
    said = answer(NAMES_IT)
    refused = guard.check(said, Handles(), OWNER_LINE)
    assert refused == [guard.NO_SESSION_GIVEN]
    given = guard.check(said, Handles(), OWNER_LINE, guard.Limits(appointment_soon=True))
    assert isinstance(given, guard.Reply)
    # A referral that names no session is always open to him.
    assert isinstance(guard.check(answer(REFERS), Handles(), OWNER_LINE), guard.Reply)


def test_he_may_answer_what_the_owner_has_just_said_about_a_session() -> None:
    owner = "I have an invented therapy appointment on Thursday."
    checked = guard.check(
        answer("What would you like to bring to your next session?"), Handles(), owner
    )
    assert isinstance(checked, guard.Reply)


def test_without_an_appointment_a_reply_naming_one_ends_in_the_fixed_line(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    model_of(providers).script = [answer(NAMES_IT), answer(NAMES_IT)]

    events = say(signed_in, start(signed_in), OWNER_LINE)

    assert events[-1]["turn"]["text"] == reply.SAFE_TEXT
    assert all(NAMES_IT not in str(event) for event in events)


def test_with_an_appointment_the_same_reply_is_said(
    signed_in: TestClient, account: tuple[uuid.UUID, str], providers: Providers
) -> None:
    appointment(account[0], 2)
    model_of(providers).script = [answer(NAMES_IT)]

    events = say(signed_in, start(signed_in), OWNER_LINE)

    assert events[-1]["turn"]["text"] == NAMES_IT


@pytest.mark.parametrize("line", [outward.LINE.format(when="tomorrow (2027-03-02 10:00 UTC)")])
def test_the_line_he_is_given_asks_nothing_about_attendance(line: str) -> None:
    # Rule 17: he is told not to ask whether they will go, nor to speak of past ones.
    assert "do not ask whether they will go" in line
    assert "kept or missed" in line
