"""What people are called on the atlas (D-166).

The owner's rules: a person's rune carries their own name when it is known, who they are
to the owner is a note under it, and a word such as "her" is nobody's name, because it is
said of everybody. Nothing here changes what is stored: names are chosen when they are read,
so an edit the owner makes always stands.
"""

import re
from collections.abc import Iterable

from atlas.domain.text import collapse_whitespace, normalize_name

PRONOUNS = frozenset(
    [
        "i",
        "me",
        "my",
        "mine",
        "myself",
        "you",
        "your",
        "yours",
        "yourself",
        "he",
        "him",
        "his",
        "himself",
        "she",
        "her",
        "hers",
        "herself",
        "it",
        "its",
        "itself",
        "we",
        "us",
        "our",
        "ours",
        "ourselves",
        "they",
        "them",
        "their",
        "theirs",
        "themselves",
        "themself",
        "this",
        "that",
        "these",
        "those",
        "who",
        "whom",
        "someone",
        "somebody",
        "anyone",
        "anybody",
        "everyone",
        "everybody",
        "one",
        "another",
        "other",
        "others",
    ]
)
# "my girlfriend", "the owner's father", "his mother": who someone is, and not a name.
_OF_SOMEONE = re.compile(
    r"^(?:the\s+owner['\u2019]?s?|owner['\u2019]s|my|our|your|his|her|their|the|a|an)\s+",
    re.IGNORECASE,
)
_KIN = frozenset(
    [
        "mum",
        "mom",
        "mummy",
        "mommy",
        "mama",
        "mamma",
        "mother",
        "dad",
        "daddy",
        "papa",
        "father",
        "parent",
        "parents",
        "sister",
        "brother",
        "sibling",
        "son",
        "daughter",
        "child",
        "wife",
        "husband",
        "spouse",
        "partner",
        "girlfriend",
        "boyfriend",
        "fiance",
        "fiancé",
        "fiancee",
        "fiancée",
        "ex",
        "grandma",
        "grandmother",
        "granny",
        "grandpa",
        "grandfather",
        "grandad",
        "granddad",
        "aunt",
        "auntie",
        "uncle",
        "cousin",
        "niece",
        "nephew",
        "stepmother",
        "stepfather",
        "stepmum",
        "stepmom",
        "stepdad",
        "friend",
        "roommate",
        "flatmate",
        "housemate",
        "neighbour",
        "neighbor",
        "boss",
        "manager",
        "colleague",
        "coworker",
        "teacher",
        "doctor",
        "therapist",
        "counsellor",
        "counselor",
        "psychologist",
        "psychiatrist",
        "coach",
        "mentor",
    ]
)
# Words before a relationship that say when it holds and not what it is.
_NOW = re.compile(r"^(?:current|present)\s+", re.IGNORECASE)
_WEEKDAYS = "monday|tuesday|wednesday|thursday|friday|saturday|sunday"
# What was only so for a few days when it was said, and is stale soon after.
_PASSING = re.compile(
    rf"\b(?:(?:until|till|by|on|this|next|coming|last)\s+(?:the\s+)?(?:{_WEEKDAYS}|week(?:end)?|month)"
    r"|today|tonight|tomorrow|yesterday|right now|at the moment|this (?:morning|afternoon|evening)"
    r"|currently (?:visiting|staying|away|travelling|traveling|in town))\b",
    re.IGNORECASE,
)
_SENTENCES = re.compile(r"(?<=[.!?])\s+")


def is_pronoun(name: str) -> bool:
    return normalize_name(name) in PRONOUNS


def real_names(names: Iterable[str]) -> list[str]:
    """The names worth keeping of a person: none that is said of everybody."""
    return [name for name in names if not is_pronoun(name)]


def role_in(name: str) -> str | None:
    """Who someone is, when that is all their name says: "girlfriend" for "My girlfriend"."""
    bare = _NOW.sub("", _OF_SOMEONE.sub("", collapse_whitespace(name)))
    words = normalize_name(bare).split()
    said_as_role = bool(_OF_SOMEONE.match(collapse_whitespace(name)))
    if words and (words[-1] in _KIN and len(words) <= 2 and (said_as_role or len(words) == 1)):
        return bare[:1].lower() + bare[1:]
    return None


def _is_given_name(name: str, relationship: str | None) -> bool:
    words = collapse_whitespace(name).split()
    return (
        0 < len(words) <= 3
        and all(word[:1].isupper() for word in words)
        and not _OF_SOMEONE.match(name)
        and not is_pronoun(name)
        and role_in(name) is None
        and normalize_name(name) != normalize_name(relationship or "")
    )


def own_name(name: str, others: Iterable[str], relationship: str | None = None) -> str:
    """The person's own name when it is known and they are stored as "my girlfriend"."""
    if role_in(name) is None and not is_pronoun(name):
        return name
    return next((other for other in others if _is_given_name(other, relationship)), name)


def who_line(
    owner: str | None, name: str, relationship: str | None, others: Iterable[str] = ()
) -> str | None:
    """Who a person is to the owner, as a note: "Sam's girlfriend". The owner's own word,
    from a name such as "my girlfriend", comes before the word a model chose."""
    own = (role_in(other) for other in others if re.match(r"my\s", other, re.IGNORECASE))
    role = (
        role_in(name)
        or next(filter(None, own), None)
        or _NOW.sub("", collapse_whitespace(relationship or ""))
    )
    role = _OF_SOMEONE.sub("", role).strip().rstrip(".")
    # "Mum" needs no note that she is the owner's mum.
    if not role or role.casefold() == name.casefold():
        return None
    role = role if role[1:2].isupper() else role[:1].lower() + role[1:]
    return f"{possessive(owner)} {role}"


def possessive(owner: str | None) -> str:
    if not owner:
        return "Your"
    return f"{owner}\u2019" if owner.endswith("s") else f"{owner}\u2019s"


def lasting(description: str) -> str:
    """A description without the sentences that were only true for a few days."""
    kept = [s for s in _SENTENCES.split(collapse_whitespace(description)) if not _PASSING.search(s)]
    return " ".join(kept)


def with_owner(text: str, owner: str | None) -> str:
    """The owner by name, where a description says "the owner"."""
    if not owner:
        return text
    text = re.sub(r"\bthe owner['\u2019]s\b", possessive(owner), text, flags=re.IGNORECASE)
    return re.sub(r"\bthe owner\b(?! of\b)", lambda _: owner, text, flags=re.IGNORECASE)
