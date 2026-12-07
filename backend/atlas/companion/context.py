"""What Ljós is given for one reply (plan v2 section 8.3).

For now the minimal context: the standing block, his state, and the recent turns of
this conversation. The atlas, the profile brief and the rest arrive in M11.
"""

from dataclasses import dataclass

from atlas.companion.prompts import load_prompt, prompt_version
from atlas.db.models import ConversationTurn
from atlas.providers.base import ChatMessage, TextBlock

# The standing prompt. A stand-in until the persona file is written and reviewed (D-092).
STANDING = "standin"
STANDING_VERSION = 0
# How many of the latest turns are sent as they were said.
RECENT_TURNS = 30

STATE_LINES = {
    "listening": "Your state now: listening. Short replies. Reflect what you heard. Ask little.",
    "curious": "Your state now: curious. The owner has energy; you may ask one open question.",
    "playful": "Your state now: playful. Lighter wording, still brief.",
    "quiet": (
        "Your state now: quiet. Minimal words. Ask nothing about the owner's life. "
        "No exclamation marks."
    ),
}

# Rules that follow from what this build can do, not from who Ljós is.
LIMITS = (
    "You have only this conversation in front of you. Do not say you remember anything "
    "from before it, and make no claim about the owner beyond what they have said here. "
    "Answer in plain text, without lists or headings."
)


@dataclass(frozen=True)
class Context:
    system: list[TextBlock]
    messages: list[ChatMessage]
    prompt_version: str


def build_context(state: str, turns: list[ConversationTurn]) -> Context:
    """The standing block, the state, and the latest turns, oldest first.

    The turns sent always begin with one of the owner's, as the model expects.
    """
    recent = sorted(turns, key=lambda turn: turn.idx)[-RECENT_TURNS:]
    while recent and recent[0].role != "owner":
        recent = recent[1:]
    return Context(
        system=[
            TextBlock(load_prompt(STANDING, STANDING_VERSION), cache=True),
            TextBlock(f"{STATE_LINES[state]}\n\n{LIMITS}"),
        ],
        messages=[ChatMessage(turn.role, turn.text) for turn in recent],
        prompt_version=prompt_version(STANDING, STANDING_VERSION),
    )
