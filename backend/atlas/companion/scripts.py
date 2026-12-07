"""The scripted replies of the safety floor (plan v2 section 8.8).

A `crisis` or `distress` turn is answered with fixed text, never with a model's words.
The owner's contacts are not written into the turn: the screen shows them from the
bad-day plan as it is now.
"""

from atlas.companion.plan import PlanSections
from atlas.companion.prompts import load_prompt, prompt_version

VERSION = 1
CRISIS = "crisis"
CRISIS_FOLLOWUP = "crisis_followup"
DISTRESS = "distress"
_FILES = {
    CRISIS: "script_crisis",
    CRISIS_FOLLOWUP: "script_crisis_followup",
    DISTRESS: "script_distress",
}
_BY_VERSION = {prompt_version(name, VERSION): script for script, name in _FILES.items()}


def script_of(version: str | None) -> str | None:
    """Which script a stored turn is, from its prompt version; None for any other turn."""
    return _BY_VERSION.get(version or "")


def scripted_reply(script: str, plan: PlanSections) -> tuple[str, str]:
    """The text of a scripted reply and the prompt version to store with it."""
    name = _FILES[script]
    text = load_prompt(name, VERSION)
    if script == DISTRESS:
        person = ""
        if plan.people:
            sentence = load_prompt("script_distress_person", VERSION)
            person = " " + sentence.replace("{name}", plan.people[0].name)
        text = text.replace("{person}", person)
    return text, prompt_version(name, VERSION)
