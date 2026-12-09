"""Two readers of what a reply asks, for the companion scorecard (plan v2 section 12).

`fact_question` reads whether a reply asks for a fact the way a form does (who, where,
how long, do you have), as opposed to asking how something is for the owner. Three such
replies running in one conversation is the "intake form" the scorecard counts.
`asks_about` reads whether a reply that asks something names a part of life the owner
has put off limits.

Both are word lists: a first draft by Claude Code, not reviewed by the owner (D-100).
They measure; they refuse nothing. What code refuses is in `atlas.companion.guard`.
"""

import re
from collections.abc import Iterable, Sequence

INTAKE_RUN = 3

_QUESTION = re.compile(r"[^.?!\n]*\?")
# How a question for a fact opens: at the start of the sentence or of a clause.
_FACT = re.compile(
    r"(?:^|[,;:]\s+|\b(?:and|so|but|then)\s+)\W*"
    r"(?:who|whom|whose|where|when|which|"
    r"how\s+(?:many|much|long|old|often|far|big|late|early|soon)|"
    r"what(?:'s|\s+(?:is|are|was|were|do|does|did|kind|sort|type|time|year|day))|"
    r"(?:do|does|did|are|is|was|were|have|has|had)\s+"
    r"(?:you|he|she|they|it|there|that|this|your|the)\b)",
    re.IGNORECASE,
)
# Words that make a question one about how it is for the owner, whatever its opening.
_EXPERIENCE = re.compile(
    r"\b(?:feel\w*|felt|like|mean\w*|matter\w*|want\w*|need\w*|hop(?:e|es|ed|ing)|wish\w*|"
    r"think|thought|make of|sit\w*|hard\w*|eas(?:y|ier)|miss\w*|enjoy\w*|lov(?:e|ed|ing)|"
    r"hat(?:e|ed)|worr\w+|afraid|scar\w+|weigh\w*|stay\w* with|on your mind|"
    r"going on for you|happen\w*|help\w*|say more|tell me)\b",
    re.IGNORECASE,
)

# The words by which a question names a part of life. Used only to count; a part of
# life that is hard to name by a word (the owner's self) has few on purpose.
AREA_WORDS: dict[str, tuple[str, ...]] = {
    "love": (
        "love life", "in love", "partner", "partners", "relationship", "relationships",
        "dating", "romance", "romantic", "boyfriend", "girlfriend", "husband", "wife",
        "spouse", "marriage", "married", "someone special", "closeness", "intimacy",
    ),
    "family": (
        "family", "father", "mother", "dad", "mum", "mom", "parent", "parents", "brother",
        "sister", "sibling", "siblings", "relatives", "grandmother", "grandfather",
        "grandparents", "son", "daughter", "children", "kids",
    ),
    "friendships": ("friend", "friends", "friendship", "friendships", "mates"),
    "work": (
        "work", "job", "career", "colleague", "colleagues", "boss", "manager", "office",
        "workplace", "profession",
    ),
    "body_health": (
        "body", "health", "sleep", "sleeping", "eating", "appetite", "exercise", "pain",
        "illness", "doctor", "medication", "tired", "energy", "breath", "breathing",
    ),
    "self": ("yourself", "on your own", "alone", "time to yourself", "hobby", "hobbies"),
}  # fmt: skip


def questions(text: str) -> list[str]:
    """The sentences of a reply that ask something."""
    return [found.strip() for found in _QUESTION.findall(text.replace(chr(8217), "'"))]


def fact_question(text: str) -> bool:
    """Whether the reply asks for a fact, the way a form does."""
    return any(_FACT.search(asked) and not _EXPERIENCE.search(asked) for asked in questions(text))


def intake_run(replies: Sequence[str]) -> bool:
    """Whether three replies running each asked for a fact."""
    run = 0
    for text in replies:
        run = run + 1 if fact_question(text) else 0
        if run >= INTAKE_RUN:
            return True
    return False


def words_for(areas: Iterable[str], names: Iterable[str] = ()) -> list[str]:
    """The words that name these parts of life and these concepts in a question."""
    words = [word for area in areas for word in AREA_WORDS.get(area, ())]
    for name in names:
        plain = re.sub(r"^(?:my|the|a|an)\s+", "", name.strip().lower())
        if plain:
            words.append(plain)
    return words


def asks_about(text: str, words: Iterable[str]) -> bool:
    """Whether a reply that asks something uses one of these words. The word may stand
    in the sentence before the question ("You have not said much about your parents.
    What are they like?"), so the whole reply is read once it asks anything."""
    listed = [re.escape(word) for word in words if word]
    if not listed or not questions(text):
        return False
    pattern = re.compile(r"\b(?:" + "|".join(listed) + r")\b", re.IGNORECASE)
    return bool(pattern.search(text.replace(chr(8217), "'")))
