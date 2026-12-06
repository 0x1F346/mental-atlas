"""Turn cleanup: drop acknowledgement turns so the speech around them reads as one turn.

In a recorded conversation the listener says "mm-hmm" or "yeah" while the other
person keeps talking, and the transcriber records each as a turn of its own. That
splits one stretch of speech into pieces and gives extraction turns that say nothing.

A turn is a candidate only when it is short and sits between two turns of the same
other speaker. Rules settle the clear cases without a model:

  * it follows a question: kept. "Yeah" after "do you feel ashamed?" is an answer.
  * it is nothing but listening sounds ("mm-hmm", "uh-huh"): dropped.

Everything else ("yeah", "right", "do you?") goes to the classifier, and is dropped
only when the classifier calls it a bridge with enough confidence. Anything in doubt
is kept. Dropping a turn removes its words; the caller then rebuilds the segments, so
the speech on either side joins into one turn. The provider's raw response is never
changed, so a different rule or version can always be applied again.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from atlas.providers.base import TurnInContext, TurnVerdict, Word

# Raise when the rules change in a way that should replace earlier cleaned transcripts.
CLEANUP_VERSION = 1

MAX_CANDIDATE_WORDS = 4
CONTEXT_CHARS = 300
_TOKEN = re.compile(r"[a-z']+")
_QUESTION_END = re.compile(r"\?[\"')\]]*$")
# Listening sounds: they carry no meaning in any position.
LISTENING_SOUNDS = frozenset(
    {"mm", "mmm", "mhm", "mmhmm", "hmm", "hm", "uh", "huh", "uhhuh", "um", "ah", "oh"}
)

BY_RULE = "rule"
BY_CLASSIFIER = "classifier"


@dataclass
class Turn:
    speaker: str
    words: list[Word]

    @property
    def text(self) -> str:
        return " ".join(word.text for word in self.words)


@dataclass(frozen=True)
class Dropped:
    """A removed turn, by time only. Its text stays in the raw response and nowhere else."""

    start_ms: int
    end_ms: int
    by: str


@dataclass
class Cleaned:
    words: list[Word]
    turns: int = 0
    candidates: int = 0
    classified: int = 0
    dropped: list[Dropped] = field(default_factory=list)


def build_turns(words: list[Word]) -> list[Turn]:
    """Consecutive words from one speaker are one turn."""
    turns: list[Turn] = []
    for word in words:
        if not word.text.strip():
            continue
        if turns and turns[-1].speaker == word.speaker:
            turns[-1].words.append(word)
        else:
            turns.append(Turn(word.speaker, [word]))
    return turns


def _tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.casefold().replace("-", ""))


def is_candidate(turns: list[Turn], index: int) -> bool:
    """A short turn between two turns of the same other speaker."""
    if index <= 0 or index >= len(turns) - 1:
        return False
    turn, before, after = turns[index], turns[index - 1], turns[index + 1]
    return (
        len(turn.words) <= MAX_CANDIDATE_WORDS
        and before.speaker == after.speaker
        and before.speaker != turn.speaker
    )


def rule(turns: list[Turn], index: int) -> bool | None:
    """True to drop, False to keep, None when only the classifier can tell."""
    if _QUESTION_END.search(turns[index - 1].text):
        return False
    tokens = _tokens(turns[index].text)
    if not tokens:
        return True  # Punctuation or noise only.
    if all(token in LISTENING_SOUNDS for token in tokens) and "?" not in turns[index].text:
        return True
    return None


def in_context(turns: list[Turn], index: int) -> TurnInContext:
    return TurnInContext(
        before=turns[index - 1].text[-CONTEXT_CHARS:],
        turn=turns[index].text,
        after=turns[index + 1].text[:CONTEXT_CHARS],
    )


def clean(
    words: list[Word],
    classify: Callable[[TurnInContext], TurnVerdict],
    threshold: float,
) -> Cleaned:
    """Remove bridge turns. One pass: a turn is judged against its neighbours as recorded."""
    turns = build_turns(words)
    result = Cleaned(words=[], turns=len(turns))
    for index, turn in enumerate(turns):
        drop_by: str | None = None
        if is_candidate(turns, index):
            result.candidates += 1
            ruled = rule(turns, index)
            if ruled is None:
                result.classified += 1
                verdict = classify(in_context(turns, index))
                if verdict.bridge and verdict.confidence >= threshold:
                    drop_by = BY_CLASSIFIER
            elif ruled:
                drop_by = BY_RULE
        if drop_by is None:
            result.words.extend(turn.words)
        else:
            result.dropped.append(Dropped(turn.words[0].start_ms, turn.words[-1].end_ms, drop_by))
    return result
