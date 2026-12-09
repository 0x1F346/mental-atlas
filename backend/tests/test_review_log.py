"""Why a reply was rejected can be read in the log (review 2026-12, F-52)."""

import io
import json

from atlas.companion import reply
from atlas.logging import REDACTED, Logger


def logged(codes: list[str]) -> str:
    stream = io.StringIO()
    Logger("test", stream).info("companion.reply_rejected", codes=reply._codes(codes))
    return str(json.loads(stream.getvalue())["codes"])


def test_two_check_codes_are_logged_and_not_redacted() -> None:
    assert logged(["uncited_claim"]) == "uncited_claim"
    two = logged(["uncited_claim", reply.CITED_ITEM_GONE])
    assert two != REDACTED and "uncited_claim" in two and reply.CITED_ITEM_GONE in two


def test_many_check_codes_are_cut_short_and_still_not_redacted() -> None:
    many = logged([f"an_invented_check_code_{n}" for n in range(12)])
    assert many != REDACTED and many.endswith("/and_more") and len(many) <= 80
