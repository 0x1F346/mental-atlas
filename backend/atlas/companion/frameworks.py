"""The way of understanding people that Ljós leans on, when the owner has picked one
(D-152).

It colours what he notices and asks. It changes neither what the atlas holds nor how
sure any of it is, and a reading through it is offered as a possibility. Each framework
is one prompt file, sent after the persona and the stance with the rules they share.
"""

from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.companion.prompts import load_prompt, prompt_version
from atlas.db.models import UserSettings


class Framework(StrEnum):
    NONE = "none"
    PSYCHODYNAMIC = "psychodynamic"
    CBT = "cbt"
    IFS = "ifs"
    PERSON_CENTRED = "person_centred"
    ACT = "act"


SHARED = "framework_shared"
SHARED_VERSION = 1
FRAMEWORK_VERSION = 1


def chosen(session: Session) -> Framework:
    """The one the owner has picked. None until they pick one."""
    return Framework(session.scalar(select(UserSettings.companion_framework)) or Framework.NONE)


def block(framework: Framework) -> str | None:
    """What a prompt is given for this framework, if any."""
    if framework is Framework.NONE:
        return None
    return "\n\n".join(
        [
            load_prompt(SHARED, SHARED_VERSION),
            load_prompt(f"framework_{framework}", FRAMEWORK_VERSION),
        ]
    )


def version(framework: Framework) -> str:
    return prompt_version(f"framework_{framework}", FRAMEWORK_VERSION)
