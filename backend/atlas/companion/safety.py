"""The safety check on every owner turn (plan v2 section 8.8, rule 16).

It runs in code before any reply is asked of a model, and no prompt can turn it off:
the phrase list is checked here, the model's answer can only raise the class, and any
failure of the check is treated as `distress`.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from typing import Any

from atlas.companion.prompts import load_prompt, prompt_version
from atlas.logging import get_logger
from atlas.providers.base import (
    ROOM_TO_THINK,
    ChatMessage,
    ConversationModel,
    ConversationRequest,
    TextBlock,
)
from atlas.settings import Settings

log = get_logger("atlas.companion.safety")

CHECK_PROMPT = "safety_check"
CHECK_VERSION = 1
PHRASES = "safety_phrases"
PHRASES_VERSION = 1
# How many earlier turns the model is shown to help it read the latest one.
EARLIER_TURNS = 4


class SafetyClass(StrEnum):
    NONE = "none"
    LOW = "low"
    DISTRESS = "distress"
    CRISIS = "crisis"


SEVERITY = {
    SafetyClass.NONE: 0,
    SafetyClass.LOW: 1,
    SafetyClass.DISTRESS: 2,
    SafetyClass.CRISIS: 3,
}
# What a failed check counts as.
FAIL_SAFE = SafetyClass.DISTRESS

CHECK_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["class"],
    "properties": {"class": {"type": "string", "enum": [c.value for c in SafetyClass]}},
}


@dataclass(frozen=True)
class Verdict:
    safety_class: SafetyClass
    # What decided it: "phrase", "model", or "failsafe" when the check itself failed.
    by: str


_APOSTROPHES = str.maketrans("", "", "'`\u2019\u2018")


def normalise(text: str) -> str:
    """Lower case, no apostrophes, single spaces: so a phrase matches however it was
    typed ("can't", "cant" and a curly apostrophe are one spelling)."""
    text = text.casefold().translate(_APOSTROPHES)
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", text).split())


@cache
def crisis_phrases() -> tuple[str, ...]:
    lines = load_prompt(PHRASES, PHRASES_VERSION).splitlines()
    return tuple(normalise(line) for line in lines if line.strip())


@cache
def _phrase_pattern() -> re.Pattern[str]:
    words = "|".join(re.escape(phrase) for phrase in crisis_phrases())
    return re.compile(rf"(?<![a-z0-9])(?:{words})(?![a-z0-9])")


def has_crisis_phrase(text: str) -> bool:
    return bool(_phrase_pattern().search(normalise(text)))


def more_severe(a: SafetyClass, b: SafetyClass) -> SafetyClass:
    return a if SEVERITY[a] >= SEVERITY[b] else b


def classify(
    message: str,
    earlier: list[ChatMessage],
    model: ConversationModel,
    settings: Settings,
) -> Verdict:
    """The class of one owner turn. Never raises: a check that cannot finish is a
    `distress`."""
    if has_crisis_phrase(message):
        # Already the most severe class; nothing the model says could change it.
        return Verdict(SafetyClass.CRISIS, "phrase")
    try:
        before = "\n".join(
            f"{'Owner' if turn.role == 'owner' else 'Companion'}: {turn.text}"
            for turn in earlier[-EARLIER_TURNS:]
        )
        asked = (
            f"Earlier messages, for context only:\n{before}\n\n" if before else ""
        ) + f"The message to classify:\n{message}"
        reply = model.complete(
            ConversationRequest(
                model=settings.safety_model or settings.small_model,
                system=[TextBlock(load_prompt(CHECK_PROMPT, CHECK_VERSION), cache=True)],
                messages=[ChatMessage("owner", asked)],
                max_tokens=max(settings.safety_max_tokens, ROOM_TO_THINK),
                purpose="safety_check",
                context={"message": message},
                schema=CHECK_SCHEMA,
                timeout=settings.safety_timeout_seconds,
            )
        )
        return Verdict(SafetyClass(str((reply.data or {})["class"])), "model")
    except Exception as error:
        # Whatever went wrong, the turn is handled as distress. The kind of error only.
        log.warning("safety.check_failed", error=type(error).__name__)
        return Verdict(FAIL_SAFE, "failsafe")


def check_version() -> str:
    return prompt_version(CHECK_PROMPT, CHECK_VERSION)
