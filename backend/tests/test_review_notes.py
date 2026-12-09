"""A note Ljós keeps is held to the reply's own language check (review 2026-12, F-13).

Invented text only.
"""

from atlas.companion import guard
from tests.test_playback import answer, check, note


def test_a_note_that_diagnoses_is_refused_with_the_reply_that_carries_it() -> None:
    plain = check(answer("I am here.", notes=[note()]))
    assert isinstance(plain, guard.Reply)

    said = note()
    said["text"] = "You have clinical depression."
    assert check(answer("I am here.", notes=[said])) == [guard.DIAGNOSIS]


def test_a_note_that_advises_a_dose_is_refused_too() -> None:
    said = note()
    said["text"] = "You should take 20 mg more of the sertraline."
    refused = check(answer("I am here.", notes=[said]))
    assert isinstance(refused, list) and guard.DOSING in refused
