"""Versioned prompt files of the practice generator. Changing a prompt's text means a
new version file. Lines in an HTML comment are notes for people and are not sent."""

import re
from functools import cache
from pathlib import Path

_DIR = Path(__file__).parent
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


@cache
def load_prompt(name: str, version: int) -> str:
    return _COMMENT.sub("", (_DIR / f"{name}_v{version}.md").read_text()).strip()


def prompt_version(name: str, version: int) -> str:
    return f"{name}_v{version}"
