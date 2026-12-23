"""Chapters: the parts of a life the owner looks at the atlas through (D-121).

A chapter is a way of looking, not a place things are kept. A concept is in every
chapter it was lived in: a mother is in all three, one afternoon at school in one.

Where the answer comes from, in order:

1. The owner said so (`nodes.chapters`). Their word is the whole answer.
2. What was said about time. The dates the statements behind it are about, and an event's
   or a situation's own dates, against the year the owner was born; and the plain words
   for a time of life, such as "when I was seven" or "in high school".
3. Nothing. Then it has no time yet, and is shown as having none. It is never guessed,
   and the day something was said is never taken for the day it happened.

These are pure functions: no database and no clock.
"""

import datetime
import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from atlas.domain.generated.vocabulary import NodeType


class Chapter(StrEnum):
    """In the order they are lived."""

    CHILDHOOD = "childhood"
    ADOLESCENCE = "adolescence"
    ADULTHOOD = "adulthood"


CHAPTERS: tuple[Chapter, ...] = tuple(Chapter)
CHAPTER_NAMES: dict[Chapter, str] = {
    Chapter.CHILDHOOD: "Childhood",
    Chapter.ADOLESCENCE: "Adolescence",
    Chapter.ADULTHOOD: "Adulthood",
}
# The ages adolescence and adulthood start at, until the owner sets their own.
ADOLESCENCE_FROM = 13
ADULTHOOD_FROM = 18
MIN_AGE, MAX_AGE = 5, 40
# An event dated no better than this still says which chapter it was in.
_DATED_ATTRIBUTES: dict[str, tuple[str, str]] = {
    NodeType.EVENT.value: ("when", "when"),
    NodeType.SITUATION.value: ("start", "end"),
}

Period = tuple[datetime.date, datetime.date]


@dataclass(frozen=True)
class ChapterSettings:
    """When each chapter was, for this owner. Without a birth year no date can be placed."""

    birth_year: int | None = None
    adolescence_from: int = ADOLESCENCE_FROM
    adulthood_from: int = ADULTHOOD_FROM

    def first_year(self, chapter: Chapter) -> int | None:
        """The first calendar year of a chapter. Years, not birthdays: a date in the
        year of a birthday may be placed one chapter late by a few months."""
        if self.birth_year is None:
            return None
        ages = {
            Chapter.CHILDHOOD: 0,
            Chapter.ADOLESCENCE: self.adolescence_from,
            Chapter.ADULTHOOD: self.adulthood_from,
        }
        return self.birth_year + ages[chapter]

    def chapter_of(self, day: datetime.date) -> Chapter | None:
        """The chapter a day was in; none without a birth year or before the birth."""
        if self.birth_year is None or day.year < self.birth_year:
            return None
        found = Chapter.CHILDHOOD
        for chapter in CHAPTERS:
            first = self.first_year(chapter)
            if first is not None and day.year >= first:
                found = chapter
        return found

    def at_age(self, age: int) -> Chapter:
        if age >= self.adulthood_from:
            return Chapter.ADULTHOOD
        return Chapter.ADOLESCENCE if age >= self.adolescence_from else Chapter.CHILDHOOD

    def spanned(self, period: Period) -> set[Chapter]:
        """Every chapter a period touches. One that starts before the birth, such as a
        parent's own story, is counted from the birth on."""
        if self.birth_year is None:
            return set()
        start, end = min(period), max(period)
        last = self.chapter_of(end)
        if last is None:
            return set()
        first = self.chapter_of(start) or Chapter.CHILDHOOD
        return set(CHAPTERS[CHAPTERS.index(first) : CHAPTERS.index(last) + 1])

    def of_periods(self, periods: Iterable[Period]) -> list[Chapter]:
        found: set[Chapter] = set()
        for period in periods:
            found |= self.spanned(period)
        return in_order(found)


def in_order(chapters: Iterable[Chapter]) -> list[Chapter]:
    wanted = set(chapters)
    return [chapter for chapter in CHAPTERS if chapter in wanted]


def period(start: datetime.date | None, end: datetime.date | None) -> Period | None:
    """A period from what is known of its two ends. One known end stands for both: where
    the other lies is not known, and it is not made up."""
    known = [day for day in (start, end) if day is not None]
    return (min(known), max(known)) if known else None


def lasting(start: datetime.date | None, end: datetime.date | None) -> Period | None:
    """The time something held for. With no end it still holds; with no start it always did."""
    if start is None and end is None:
        return None
    return period(start or datetime.date.min, end or datetime.date.max)


def carries_on(words: str | None) -> bool:
    """Whether a phrase of time says that something went on from then: "ever since 1997"."""
    return bool(words and _CARRIES_ON.search(words.casefold()))


def attribute_period(node_type: str, attributes: dict[str, object]) -> Period | None:
    """An event's own date, or a situation's start and end. A situation that began and is
    said to be going on now has not ended: it is in every chapter since."""
    names = _DATED_ATTRIBUTES.get(node_type)
    if names is None:
        return None
    start, end = (_day(attributes.get(name)) for name in names)
    if start is not None and end is None and attributes.get("time_status") == "current":
        end = datetime.date.max
    return period(start, end)


def _day(value: object) -> datetime.date | None:
    if value in (None, ""):
        return None
    try:
        return datetime.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def of_link(
    first: list[Chapter] | None, second: list[Chapter] | None, dated: list[Chapter]
) -> list[Chapter]:
    """The chapters a relationship is shown in.

    Each end is its chapters, or None when it has no time yet. A relationship is shown
    where both ends are. When its own statements are dated they narrow that down, so a
    mother and a fear may be joined in childhood only although both are still here. Ends
    that share no chapter leave it empty: the relationship crosses between chapters.
    """
    if first is None or second is None:
        shared = first if second is None else second
        return dated if shared is None else (in_order(set(shared) & set(dated)) or shared)
    shared = in_order(set(first) & set(second))
    return in_order(set(shared) & set(dated)) or shared


# --- Plain words for a time of life ----------------------------------------------------

_ONES = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
_TEENS = (
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen",
    "eighteen", "nineteen",
)  # fmt: skip
_TENS = ("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
_NUMBERS = {word: number for number, word in enumerate((*_ONES, *_TEENS), start=1)} | {
    word: 10 * number for number, word in enumerate(_TENS, start=2)
}
_N = (
    rf"(\d{{1,2}}|(?:{'|'.join(_TENS)})(?:[\s-](?:{'|'.join(_ONES)}))?"
    rf"|{'|'.join((*_TEENS, *_ONES))})"
)
_ABOUT = r"(?:(?:about|around|maybe|like|only|just|almost|nearly|roughly)\s+)?"
# A number after "I was" is an age unless something follows that it counts: "ten minutes
# late", "two years into it", "one of five".
_AN_AGE = (
    r"(?!\s*(?:%|percent|minutes?|hours?|days?|weeks?|months?|years?(?![\s-]old)|of\b"
    r"|miles?|km|kilos?|pounds?|lbs?))"
)
_AGES = re.compile(
    rf"\b(?:i was|i turned|i'd turned|turning|ages?(?: of)?|aged)\s+{_ABOUT}{_N}\b{_AN_AGE}"
    rf"(?:\s*(?:to|and|or|until|-|\u2013)\s*{_N}\b{_AN_AGE})?"
)
_YEARS_OLD = re.compile(rf"\b{_N}[\s-]years?[\s-]old\b")


def _age(text: str) -> int:
    if text.isdigit():
        return int(text)
    return sum(_NUMBERS[word] for word in re.split(r"[\s-]", text))


_CHILD, _TEEN, _ADULT = CHAPTERS
# Phrases that name a part of a life outright. A vaguer one ("back then", "when I was
# young", "at school") is left alone: it could be either.
_PHRASES: tuple[tuple[re.Pattern[str], tuple[Chapter, ...]], ...] = tuple(
    (re.compile(rf"\b(?:{pattern})\b"), chapters)
    for pattern, chapters in (
        (r"(?:my|all my|the) whole life|all my life|my entire life", CHAPTERS),
        (r"childhood|as an? (?:small |little |young )?(?:child|kid|boy|girl|toddler)", (_CHILD,)),
        (r"i was (?:just |only |still )?(?:an? )?(?:small |little |young )?"
         r"(?:child|kid|boy|girl|toddler)", (_CHILD,)),
        (r"i was (?:very |really |so )?(?:little|small)", (_CHILD,)),
        (r"kindergarten|pre-?school|nursery school|primary school|elementary school|grade school",
         (_CHILD,)),
        (r"growing up", (_CHILD, _TEEN)),
        (r"adolescen(?:ce|t)|teen(?:age|aged|ager|agers|s)?|middle school|junior high"
         r"|high school|secondary school|sixth form", (_TEEN,)),
        (r"adulthood|as an adult|adult life|college|university|uni|grad(?:uate)? school",
         (_ADULT,)),
        (r"in my (?:early |mid[- ]?|late )?"
         r"(?:twenties|thirties|forties|fifties|sixties|seventies|[2-7]0'?s)", (_ADULT,)),
    )
)  # fmt: skip
_CARRIES_ON = re.compile(r"\bsince\b")
_SINCE = re.compile(r"\b(?:ever )?since\b[^,.;]*$")
# "After high school" is not high school, and "his childhood" is not the owner's.
_AWAY = re.compile(
    r"(?:\b(?:before|after)\s+(?:i (?:went|got) to |i left |my |the )?"
    r"|(?:\b(?:his|her|their|your|whose)|'s)\s+(?:own |early |late |whole )?)$"
)


def in_words(text: str | None, settings: ChapterSettings) -> list[Chapter]:
    """The chapters a phrase of time names, such as "when I was about seven".

    Only words that say an age or name a part of a life count. "Since" carries on from
    there: "ever since I was seven" is childhood and everything after it. No year of birth
    is needed.
    """
    if not text:
        return []
    said = " ".join(text.casefold().replace("\u2019", "'").split())
    found: set[Chapter] = set()

    def add(at: int, chapters: Iterable[Chapter]) -> None:
        before = said[:at]
        if _AWAY.search(before):
            return
        named = in_order(chapters)
        found.update(named)
        if _SINCE.search(before):
            found.update(CHAPTERS[CHAPTERS.index(named[0]) :])

    for match in _AGES.finditer(said):
        ages = [_age(number) for number in match.groups() if number]
        first, last = settings.at_age(min(ages)), settings.at_age(max(ages))
        add(match.start(), CHAPTERS[CHAPTERS.index(first) : CHAPTERS.index(last) + 1])
    for match in _YEARS_OLD.finditer(said):
        add(match.start(), [settings.at_age(_age(match.group(1)))])
    for pattern, chapters in _PHRASES:
        for match in pattern.finditer(said):
            add(match.start(), chapters)
    return in_order(found)
