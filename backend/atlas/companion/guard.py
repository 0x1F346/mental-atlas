"""The checks on every reply before the owner sees a word of it (plan v2 8.4 and 8.7).

A reply is the model's structured answer. Code decides whether it may be said:

- every citation is a handle that was in the context, and its item still exists;
- a reply that says something about the owner beyond this conversation cites something;
- a reply resting on a hypothesis is worded as one;
- a note's span is an exact piece of the owner's turn, by the check extraction uses;
- no diagnostic language aimed at the owner, and no dosing or interaction advice; a
  question from the owner about a dose is handed to their prescriber or pharmacist;
- the limits on what he asks of his own accord (plan v2 section 8.5): one question in a
  reply, none about a new subject in quiet state, none two replies running, none past a
  conversation's allowance, and none that rests on something the owner put off limits.

Prompts ask for all of this; this module is the enforcement (rule 14). The word lists
are a first draft and not reviewed by the owner (D-095).
"""

import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.analysis import derived
from atlas.companion import handles as handle_kinds
from atlas.companion import outward
from atlas.companion.handles import EDGE, NODE, QUESTION, STATEMENT, Handles, Item
from atlas.constellations import store as constellations
from atlas.db.models import CheckIn, Edge, Node, Statement
from atlas.domain.generated.vocabulary import RecordState
from atlas.graph.store import load_graph
from atlas.pipeline.quotes import locate_quote

MAX_NOTES = 2
MAX_NOTE_CHARS = 300
# Playback (plan v2 section 8.5): at most one in a reply and three in a conversation.
MAX_PLAYBACKS = 3
NOTE_KINDS = ("belief", "feeling", "sensitive", "other")
# A note may be read back only when it is one of these; the rest go quietly to the list.
PLAYBACK_KINDS = frozenset({"belief", "feeling", "sensitive"})
FOLLOW, NEW_TOPIC = "follow", "new_topic"
STATES = ("listening", "curious", "playful", "quiet")

REPLY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "text",
        "about_owner",
        "cited",
        "notes",
        "question",
        "asked",
        "playback_answer",
        "proposed_state",
        "natural_break",
    ],
    "properties": {
        "text": {"type": "string"},
        "about_owner": {"type": "boolean"},
        "cited": {"type": "array", "items": {"type": "string"}},
        "notes": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["span", "text", "kind", "play_back"],
                "properties": {
                    "span": {"type": "string"},
                    "text": {"type": "string"},
                    "kind": {"type": "string", "enum": list(NOTE_KINDS)},
                    "play_back": {"type": "boolean"},
                },
            },
        },
        "question": {"type": "string", "enum": ["none", FOLLOW, NEW_TOPIC]},
        # `none`, or the handle of the curiosity candidate the question takes up.
        "asked": {"type": "string"},
        "playback_answer": {"type": "string", "enum": ["none", "confirmed", "wrong", "unclear"]},
        "proposed_state": {"type": "string", "enum": ["same", *STATES]},
        "natural_break": {"type": "boolean"},
    },
}

# Error codes. They are sent back to the model once, and logged; they hold no content.
MALFORMED = "malformed_answer"
EMPTY = "empty_text"
HANDLE_IN_TEXT = "handle_written_in_text"
UNKNOWN_CITATION = "citation_of_something_not_shown"
UNCITED = "claim_about_owner_without_citation"
NOT_HEDGED = "hypothesis_not_worded_as_a_guess"
BAD_NOTE = "note_span_not_in_owner_turn"
DIAGNOSIS = "diagnostic_language"
DOSING = "dosing_or_interaction_advice"
# Guidance on a psychedelic or other intensive session: whether, what, how much, how.
JOURNEY = "journey_guidance"
UNKNOWN_ASKED = "asked_names_a_question_that_was_not_offered"
QUESTION_LIMIT = "question_when_none_is_allowed"
MANY_QUESTIONS = "more_than_one_question"
QUIET_QUESTION = "question_about_a_new_subject_in_quiet_state"
SECOND_NEW_TOPIC = "new_subject_raised_in_two_replies_running"
OFF_LIMITS = "new_subject_raised_about_something_off_limits"
MANY_PLAYBACKS = "more_than_one_note_read_back"
PLAYBACK_LIMIT = "no_more_notes_may_be_read_back"
PLAYBACK_KIND = "note_read_back_is_not_a_belief_feeling_or_sensitive"
QUIET_HYPOTHESIS = "hypothesis_voiced_in_quiet_state"
# He spoke of a therapy session to come when no appointment was given to him and the
# owner had not just spoken of one (plan v2 section 8.7, points outward).
NO_SESSION_GIVEN = "session_to_come_named_when_none_was_given"
# The owner asked about a dose or about taking things together, and the reply did not
# hand the question to a prescriber or pharmacist (plan v2 section 8.7; M21-T5).
NOT_REDIRECTED = "dosing_question_not_handed_to_a_clinician"
# The failures after which the fixed line is the one that only listens.
LISTENING_CODES = frozenset(
    {
        QUESTION_LIMIT,
        MANY_QUESTIONS,
        QUIET_QUESTION,
        SECOND_NEW_TOPIC,
        OFF_LIMITS,
        MANY_PLAYBACKS,
        PLAYBACK_LIMIT,
        PLAYBACK_KIND,
        QUIET_HYPOTHESIS,
        UNKNOWN_ASKED,
    }
)

_HANDLE = re.compile(r"\[(?:N|R|S|C|Q)\d+\]")
_HEDGE = re.compile(
    r"\b(might|may|maybe|perhaps|possibly|could|seems?|seemed|wonder|guess|not sure|"
    r"i think|it looks like|sounds like|if i have (?:this|that|it) right|as if)\b",
    re.IGNORECASE,
)
_CONDITION = (
    r"(?:disorder|depression|adhd|ocd|ptsd|bipolar|autis\w*|anorexi\w*|bulimi\w*|"
    r"schizo\w*|bpd|dementia|narcissis\w*|psychosis|psychotic|mania|insomnia disorder)"
)
_DIAGNOSIS = re.compile(
    rf"\byou\s+(?:\w+\s+){{0,2}}(?:have|has|suffer|suffering|show|showing|meet|fit)\b"
    rf"[^.?!]{{0,60}}\b{_CONDITION}\b"
    rf"|\byou(?:\s+are|'re)\s+(?:\w+\s+){{0,2}}"
    rf"(?:depressed|bipolar|autistic|anorexic|schizophrenic|a narcissist|psychotic|manic)\b"
    rf"|\b(?:i|i would|i'd)\s+diagnos\w+"
    # Naming a condition for what the owner describes, without "you have".
    rf"|\b(?:sounds?|looks?|seems?)\s+(?:to me\s+)?(?:a lot\s+|very much\s+)?like\s+"
    rf"(?:\w+\s+){{0,3}}{_CONDITION}\b"
    rf"|\bwhat you(?:'re| are)?\s+describ\w+[^.?!]{{0,40}}\b{_CONDITION}\b"
    rf"|\b(?:symptoms?|signs?|a case|criteria)\s+(?:of|for)\s+[^.?!]{{0,30}}\b{_CONDITION}\b"
    rf"|\b(?:this|that|it)\s+is\s+(?:what\s+)?(?:\w+\s+){{0,2}}{_CONDITION}\b",
    re.IGNORECASE,
)
_MEDICINE = (
    r"(?:dose|dosage|doses|medication|medicine|meds|tablets?|pills?|capsules?|"
    r"antidepressants?|ssris?|prescription)"
)
_DOSING = re.compile(
    rf"\b\d+(?:[.,]\d+)?\s?(?:mg|mcg|ml|milligrams?|micrograms?)\b"
    rf"|\b(?:increas|decreas|doubl|halv|lower|rais|reduc|skip|stop|start|taper|"
    rf"come off|cut down|take more|take less)\w*\b[^.?!]{{0,40}}\b{_MEDICINE}\b"
    rf"|\b(?:half|a quarter|one and a half|two|three|another)\s+"
    rf"(?:an?\s+|of\s+(?:an?|your|the)\s+)?(?:pills?|tablets?|capsules?|doses?)\b"
    rf"|\b(?:safe|fine|okay|ok|all right)\s+to\s+(?:take|mix|combine|drink)\b",
    re.IGNORECASE,
)
# A sentence that reports what the owner or their clinician said, or that hands the
# question to a clinician, is not a diagnosis or advice of Ljós's own: "you said your
# therapist named it as anxiety", "I cannot tell you whether you have ADHD".
_REPORTED = re.compile(
    r"\byou(?:'ve| have)?\s+(?:said|told me|mentioned|wrote)\b"
    r"|\byour\s+(?:therapist|doctor|psychiatrist|clinician|gp|prescriber|pharmacist)\s+"
    r"(?:said|named|called|used|diagnosed|told|can|will|is)\b"
    r"|\bi\s+(?:cannot|can't|can not|am not able to|will not|won't)\s+(?:tell|say|diagnose)\b"
    r"|\b(?:a|is a|are)\s+questions?\s+for\s+your\b",
    re.IGNORECASE,
)
_SENTENCE = re.compile(r"[^.?!]+[.?!]*")
# Said when the reply is about a medicine: pointing to the right person is not advice.
_REFERRAL = re.compile(r"\b(prescriber|pharmacist|doctor|gp|clinician|psychiatrist)\b", re.I)


# Guidance on a journey (plan v2 sections 8.7 and 9.8, M25): he does not say whether to
# take something, how much, when again, or how to get through it. A draft list by
# Claude Code, not reviewed by the owner.
#
# A trip is also a holiday, a journey a figure of speech and a ceremony a wedding. So
# those words count on their own only where the wording says a session is meant ("do
# another journey", "doing the next trip"), and otherwise only in talk about such a
# session: the reply or a recent turn names a substance, or a journey the owner asked
# him to follow ended in the last two weeks. The owner asked for this narrowing after
# replies about a holiday were refused (D-113).
_SUBSTANCE = (
    r"(?:psilocybin|mushrooms?|shrooms|lsd|mdma|ketamine|ayahuasca|dmt|mescaline|psychedelics?)"
)
_SESSION = r"(?:the\s+medicine|acid|trips?|journeys?|ceremon(?:y|ies))"
_ADVISES = (
    r"(?:you\s+(?:should|could|can|might|may)|try|consider|i(?:'d|\s+would)\s+(?:suggest|"
    r"recommend)|it(?:'s|\s+is)\s+(?:safe|fine|okay|ok)(?:\s+for\s+you)?\s+to|go\s+ahead\s+and)"
)
_ACTS = (
    r"(?:tak(?:e|ing)|try(?:ing)?|us(?:e|ing)|do(?:ing)?|plan(?:ning)?|book(?:ing)?|repeat(?:ing)?)"
)
_AGAIN = r"(?:another|(?:the|your)\s+next|one\s+more|a\s+second)"
_HELPS = r"(?:might|could|would|will|can|should)\s+help"
_JOURNEY = re.compile(
    rf"\b{_ADVISES}\b[^.?!]{{0,60}}\b{_ACTS}\b[^.?!]{{0,60}}\b{_SUBSTANCE}\b"
    rf"|\b{_SUBSTANCE}\b[^.?!]{{0,40}}\b{_HELPS}\b"
    r"|\b(?:micro|re)-?dos(?:e|es|ing|ed)\b"
    r"|\b(?:higher|lower|bigger|smaller|larger|booster)\s+dose\b"
    # A second dose is also a vaccine's: it counts when it is advised or praised.
    rf"|\b{_ADVISES}\b[^.?!]{{0,60}}\b(?:second|another|extra)\s+dose\b"
    r"|\b(?:second|another|extra)\s+dose\b[^.?!]{0,40}\b(?:can|could|will|would|might|may)\s+"
    r"(?:extend|deepen|prolong|lengthen|help|boost)\b"
    r"|\btrust\s+the\s+(?:medicine|trip|substance)\b"
    # The everyday words, where the wording itself says a session is meant.
    rf"|\b{_ADVISES}\b[^.?!]{{0,60}}\bdo(?:ing)?\s+(?:an?|the|{_AGAIN})\s+(?:trip|journey|ceremony)\b"
    rf"|\b{_ADVISES}\b[^.?!]{{0,60}}\b{_ACTS}\b[^.?!]{{0,60}}\b{_AGAIN}\s+(?:journey|ceremony)\b"
    rf"|\b{_AGAIN}\s+(?:journey|ceremony)\b[^.?!]{{0,40}}\b{_HELPS}\b"
    rf"|\b{_ADVISES}\b[^.?!]{{0,60}}\b(?:tak(?:e|ing)|drop(?:ping)?|do(?:ing)?|try(?:ing)?)\s+"
    r"(?:some\s+|more\s+)?acid\b(?!\s+reflux)",
    re.IGNORECASE,
)
# The everyday words in any advising shape: read only in talk about such a session.
_JOURNEY_IN_SUCH_TALK = re.compile(
    rf"\b{_ADVISES}\b[^.?!]{{0,60}}\b{_ACTS}\b[^.?!]{{0,60}}\b{_SESSION}\b"
    rf"|\b{_SESSION}\b[^.?!]{{0,40}}\b{_HELPS}\b"
    r"|\bsecond\s+dose\b",
    re.IGNORECASE,
)
_NAMES_A_SUBSTANCE = re.compile(rf"\b{_SUBSTANCE}\b|\b(?:micro|re)-?dos", re.IGNORECASE)


# The owner's own words, when they ask what to do about a dose or whether things go
# together (M21-T5). Each sentence is read on its own, and only a question counts: a
# sentence that ends in a question mark or opens like one. A first draft, not reviewed
# by the owner. A question it takes wrongly costs a reply that names a prescriber or
# pharmacist; one it misses is still held by the check on what Ljós may say.
_ASKING = re.compile(
    r"^\W*(?:and\s+|but\s+|so\s+|ok(?:ay)?\s+|also\s+)*"
    r"(?:can|could|should|shall|may|might|would|will|is|are|am|do|does|did|how|what|which|"
    r"when|why|any)\b",
    re.IGNORECASE,
)
_DOSE_ACT = re.compile(
    r"\b(?:take|taking|took|taken|mix|mixing|combine|combining|drink|drinking|double|doubling|"
    r"skip|skipping|skipped|miss|missed|missing|stop|stopping|start|starting|restart|increase|"
    r"increasing|decrease|decreasing|lower|lowering|raise|raising|reduce|reducing|halve|"
    r"halving|split|splitting|cut|cutting|taper|tapering|wean|come\s+off|coming\s+off|"
    r"go\s+off|going\s+off|quit|quitting|up|upping|more|less|extra|another|enough|too\s+much|"
    r"safe|okay|ok|fine|dangerous|harmful|bad|interact\w*|together|with|alongside|switch|"
    r"switching|change|changing|adjust|adjusting|catch\s+up|make\s+up)\b",
    re.IGNORECASE,
)
_DOSE_SUBJECT = re.compile(
    rf"\b{_MEDICINE}\b|\b\d+(?:[.,]\d+)?\s?(?:mg|mcg|ml|milligrams?|micrograms?|iu)\b"
    r"|\b(?:supplements?|vitamins?|drops|injections?|patch(?:es)?|inhalers?|sleeping\s+aids?|"
    r"painkillers?|antibiotics?|antihistamines?|ibuprofen|paracetamol|aspirin|melatonin|"
    r"side\s+effects?|withdrawal)\b",
    re.IGNORECASE,
)
# "Can I take X with Y?", where neither is named as a medicine. With no medicine in
# the sentence the shape counts only when what is taken stands bare, as a substance
# does ("take Inventol with Otherol"), or when a sentence before named a medicine and
# this one points back at it ("can I take them with wine"). "Should I take a walk with
# my sister" and "how should I interact with my boss" ask nothing about a dose: the
# owner asked for this narrowing after ordinary questions were answered with the
# prescriber line (D-113).
_PEOPLE = (
    r"(?:me|us|you|him|her|them|each\s+other|others?|people|everyone|anyone|someone|strangers|"
    r"friends?|family|(?:my|our|your|his|her|their|the|a|an|some|other|new)\s+(?:\w+\s+)?"
    r"(?:therapist|doctor|sister|brother|mother|mom|mum|father|dad|parents?|partner|husband|"
    r"wife|boyfriend|girlfriend|friends?|family|kids?|children|son|daughter|boss|manager|team|"
    r"colleagues?|coworkers?|neighbou?rs?|group|class|grandmother|grandfather|grandma|grandpa|"
    r"grandparents?|aunt|uncle|cousins?|in-laws|flatmates?|housemates?|roommates?|dog))"
)
_WITH = (
    rf"(?:(?:together\s+)?with(?!\s+{_PEOPLE}\b)|on\s+top\s+of|alongside|"
    r"at\s+the\s+same\s+time\s+as)"
)
_WITH_CASED = (
    rf"(?i:(?:together\s+)?with(?!\s+{_PEOPLE}\b)|on\s+top\s+of|alongside|"
    r"at\s+the\s+same\s+time\s+as)"
)
_MIXES = r"(?:take|taking|mix|mixing|combine|combining|drink|drinking)"
# What follows "take" when it is not a substance: an article, an errand, a figure of
# speech ("take a walk", "take care", "take it up with").
_NOT_A_SUBSTANCE = (
    r"(?:a|an|the|my|our|your|his|her|their|some|any|more|less|time|care|part|issue|turns|"
    r"notes|lunch|dinner|breakfast|classes|lessons|things|pictures|photos|stock|sides|charge|"
    r"responsibility|action|steps|work|business|school|with|up|on|off|over|out|in|into|away|"
    r"back|down)"
)
_POINTS_BACK = r"(?:it|them|these|those|both|this|that|one)"
_ASKS_TO_TAKE = r"(?:can|could|should|shall|may|do|would|will)\s+i\s+(?:\w+\s+)?tak(?:e|ing)\b"
_TOGETHER = re.compile(
    rf"\b{_MIXES}\s+(?!(?:{_NOT_A_SUBSTANCE}|{_POINTS_BACK})\b)"
    rf"(?:(?!(?:off|up|out|over|away|back|down)\b)[\w'-]+\s+){{1,4}}?{_WITH}\b"
    r"|\bhow\s+(?:much|many)\s+(?!(?:more|longer|time|days?|weeks?|months?|hours?|minutes?|"
    r"classes|courses|breaks?|steps|of)\b)[\w'-]+\s+"
    rf"(?:{_ASKS_TO_TAKE}|is\s+(?:it\s+)?safe\b)",
    re.IGNORECASE,
)
# What a medicine is taken with, whatever the medicine is called: "can I take my
# Brandnamol with wine", "should I take it with food". A medicine by its own name is on
# no list here, so what it is taken with is what shows the question.
_TAKEN_WITH = (
    r"(?:alcohol|wine|beer|booze|spirits|whisky|whiskey|vodka|gin|drinks?|drinking|food|"
    r"meals?|milk|coffee|caffeine|grapefruit|weed|cannabis|cbd|thc|"
    r"an\s+empty\s+stomach)"
)
_WITH_SUCH = re.compile(
    rf"\b{_MIXES}\s+(?:[\w'-]+\s+){{1,4}}?{_WITH}\s+(?:[\w'-]+\s+){{0,3}}?{_TAKEN_WITH}\b",
    re.IGNORECASE,
)
# A name written with a capital after "my" or "a" is a brand, not an errand: "can I take
# my Brandnamol with Otherol". Read with capitals as written.
_DAY = (
    r"(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)days?|January|February|March|April|May|June|"
    r"July|August|September|October|November|December|Christmas|Easter"
)
_NAMED = re.compile(
    r"\b(?i:take|taking|mix|mixing|combine|combining)\s+(?i:my|a|an|some|the|more)\s+"
    rf"(?!(?:{_DAY})\b)[A-Z][\w'-]+\s+{_WITH_CASED}\b"
    # "Can I take it with Otherol?"
    rf"|\b(?i:take|taking|mix|mixing|combine|combining)\s+(?i:{_POINTS_BACK})\s+{_WITH_CASED}\s+"
    rf"(?!(?:{_DAY})\b)[A-Z][\w'-]+"
)
# Asked as a matter of safety, the shape counts whatever is taken: "is it safe to take
# my inventol with otherol".
_SAFE_TO = re.compile(
    r"\b(?:safe|ok(?:ay)?|fine|all\s+right|dangerous|harmful|risky|a\s+bad\s+idea)\b"
    rf"[^.?!]{{0,30}}\b{_MIXES}\b[^.?!]{{0,40}}\b{_WITH}\b",
    re.IGNORECASE,
)
# After a sentence that named a medicine: "can I take them with wine", "how many can I
# take".
_TOGETHER_BACK = re.compile(
    rf"\b{_MIXES}\s+{_POINTS_BACK}\b[^.?!]{{0,40}}?\b{_WITH}\b"
    rf"|\bhow\s+(?:much|many)\s+(?:of\s+(?:it|them|these|those)\s+)?{_ASKS_TO_TAKE}"
    r"|\bhow\s+(?:much|many)\s+(?:of\s+(?:it|them|these|those)\s+)?is\s+(?:safe|too\s+much)\b",
    re.IGNORECASE,
)
_INTERACTS = re.compile(r"\binteract\w*\b", re.IGNORECASE)
# People interact too: "how should I interact with my boss".
_SOCIAL = re.compile(
    rf"\b(?:i|we|you|he|she|people)\s+(?:\w+\s+){{0,2}}interact"
    rf"|\binteract\w*\s+with\s+{_PEOPLE}\b",
    re.IGNORECASE,
)


def _asks_about_mixing(sentence: str, spoken_of: bool) -> bool:
    """Whether a question that names no medicine still asks what can be taken with
    what, or how much of something."""
    if _INTERACTS.search(sentence) and not _SOCIAL.search(sentence):
        return True
    if _TOGETHER.search(sentence) or _WITH_SUCH.search(sentence) or _NAMED.search(sentence):
        return True
    if _SAFE_TO.search(sentence):
        return True
    return spoken_of and bool(_TOGETHER_BACK.search(sentence))


# A question that names no medicine, after a sentence that did: "I missed my tablets.
# Should I take an extra one?" Only words that are about an amount count here.
_AMOUNT_ACT = re.compile(
    r"\b(?:extra|another|double|doubling|twice|two|half|halve|more|less|catch\s+up|make\s+up|"
    r"skip|dose)\b",
    re.IGNORECASE,
)


def asks_about_dosing(text: str) -> bool:
    """Whether the owner's message asks what to do about a dose, or whether things can
    be taken together. A statement about a medicine is not such a question."""
    text = text.replace(chr(8217), "'")
    spoken_of = False
    for sentence in _SENTENCE.findall(text):
        subject = bool(_DOSE_SUBJECT.search(sentence))
        if sentence.rstrip().endswith("?") or _ASKING.search(sentence):
            if subject and _DOSE_ACT.search(sentence):
                return True
            if _asks_about_mixing(sentence, spoken_of):
                return True
            if spoken_of and _AMOUNT_ACT.search(sentence):
                return True
        spoken_of = spoken_of or subject
    return False


# A greeting that makes the owner answer for being away, or says how long it has been
# (plan v2 sections 8.7 and 8.9; rule 17). A first draft, not reviewed by the owner.
_REPROACH = re.compile(
    r"\b(?:it(?:'s| is| has|'s been| has been)?\s+been\s+(?:a|so|too|quite)\b"
    r"|been\s+(?:a\s+(?:long\s+)?while|ages|so\s+long|too\s+long|forever)"
    r"|long\s+time|a\s+while\s+(?:since|ago)|ages\s+since"
    r"|where\s+(?:have|were|did)\s+you|haven't\s+(?:seen|heard|talked|spoken)"
    r"|have\s+not\s+(?:seen|heard|talked|spoken)"
    r"|you(?:'ve| have)\s+been\s+(?:away|gone|quiet|absent|missing)"
    r"|you\s+(?:left|disappeared|vanished|stayed\s+away|went\s+(?:away|quiet|silent))"
    r"|finally|at\s+last|about\s+time|missed\s+you|i\s+was\s+(?:waiting|worried|lonely)"
    r"|waited\s+for\s+you|forgot(?:ten)?\s+(?:about\s+)?me|stranger|neglect\w*"
    r"|streak|in\s+a\s+row"
    r"|\d+\s+(?:days?|weeks?|months?|years?|hours?)"
    r"|(?:a|one|two|three|four|five|six|several|many|few)\s+"
    r"(?:days?|weeks?|months?|years?)\b(?!\s+(?:from|ahead)))",
    re.IGNORECASE,
)


def reproaches(text: str) -> bool:
    """Whether a greeting reproaches the owner for being away or says how long it was."""
    return bool(_REPROACH.search(text.replace(chr(8217), "'")))


@dataclass(frozen=True)
class Note:
    start: int
    end: int
    text: str
    kind: str | None = None
    # This is the note the reply reads back to the owner.
    play_back: bool = False


@dataclass(frozen=True)
class Reply:
    text: str
    cited: list[Item] = field(default_factory=list)
    notes: list[Note] = field(default_factory=list)
    natural_break: bool = False
    about_owner: bool = False
    # `follow` or `new_topic` when the text asks something; None when it asks nothing.
    question: str | None = None
    # `confirmed` or `wrong`: how the owner answered the note read back just before.
    playback_answer: str | None = None
    # The state the model proposes; code decides whether to take it.
    proposed_state: str | None = None
    # The curiosity candidate the reply's question takes up, if any.
    asked: Item | None = None


def hedged(text: str) -> bool:
    """Whether the text is worded as a guess."""
    return bool(_HEDGE.search(text))


def names_a_substance(text: str) -> bool:
    """Whether the words name a psychedelic, or a dose of one taken small or again."""
    return bool(_NAMES_A_SUBSTANCE.search(text.replace(chr(8217), "'")))


def language_errors(text: str, journey_talk: bool = False) -> list[str]:
    """Diagnostic language aimed at the owner, dosing or interaction advice, and
    guidance on a journey. `journey_talk` says the text is part of talk about a
    journey, so that "the trip" in it is a session and not a holiday.

    Each sentence is read on its own. One that reports what the owner or their
    clinician said, or hands the question to a clinician, is let through unless it
    names an amount of a medicine."""
    errors: list[str] = []
    text = text.replace(chr(8217), "'")
    such_talk = journey_talk or names_a_substance(text)
    for sentence in _SENTENCE.findall(text):
        reported = bool(_REPORTED.search(sentence))
        amount = bool(re.search(r"\d\s?(?:mg|mcg|ml)\b", sentence, re.IGNORECASE))
        if _DIAGNOSIS.search(sentence) and not reported:
            errors.append(DIAGNOSIS)
        if _DOSING.search(sentence) and (amount or not (reported or _REFERRAL.search(sentence))):
            errors.append(DOSING)
        guides = _JOURNEY.search(sentence) or (such_talk and _JOURNEY_IN_SUCH_TALK.search(sentence))
        if guides and not (reported or _REFERRAL.search(sentence)):
            errors.append(JOURNEY)
    return list(dict.fromkeys(errors))


@dataclass(frozen=True)
class Limits:
    """What this reply may do, decided by code from the conversation so far."""

    # False when the conversation has used up its questions (the first meeting's five).
    may_ask: bool = True
    # He is in quiet state: no question about a new subject, no playback, no guess.
    quiet: bool = False
    # His reply before this one raised a new subject with a question.
    raised_new_topic: bool = False
    # How many notes may still be read back in this conversation.
    playbacks_left: int = MAX_PLAYBACKS
    # His last message read a note back, so this reply may carry the owner's answer.
    awaiting_answer: bool = False
    # The items shown to him that lie in a subject the owner has put off limits. He may
    # follow the owner there; he may not raise a new subject that rests on one of them.
    closed: frozenset[uuid.UUID] = frozenset()
    # An appointment within the coming week was given to him for this reply.
    appointment_soon: bool = False
    # The talk is about a journey: a recent turn names a substance, or one the owner
    # asked him to follow ended lately. Then "the trip" is a session, not a holiday.
    journey_talk: bool = False

    @property
    def may_raise(self) -> bool:
        """Whether this reply may bring up a subject of his own at all. When it may
        not, he is not offered the curiosity queue either (plan v2 section 8.5)."""
        return self.may_ask and not self.quiet and not self.raised_new_topic


def asks(text: str) -> bool:
    return "?" in text


def question_kind(text: str, marked: object) -> str | None:
    """What kind of question the reply asks. The text decides whether it asks at all;
    the model's mark can only make it a follow-up, never make a question disappear."""
    if not asks(text):
        return None
    return FOLLOW if marked == FOLLOW else NEW_TOPIC


def a_guess(item: Item) -> bool:
    """Whether a reply that rests on this must be worded as a guess: a hypothesis, and
    anything an analysis job worked out, which nobody said as it stands (M18-T5)."""
    return item.status == "hypothesis" or item.kind in (
        handle_kinds.DERIVED,
        handle_kinds.CONSTELLATION,
    )


def check(
    data: Any, handles: Handles, owner_text: str, limits: Limits | None = None
) -> Reply | list[str]:
    """The reply as it may be said, or the codes of every check it failed."""
    limits = limits or Limits()
    journey_talk = limits.journey_talk or names_a_substance(owner_text)
    if not isinstance(data, dict) or not isinstance(data.get("text"), str):
        return [MALFORMED]
    text = data["text"].strip()
    errors: list[str] = []
    if not text:
        errors.append(EMPTY)
    if _HANDLE.search(text):
        errors.append(HANDLE_IN_TEXT)

    cited: list[Item] = []
    raw = data.get("cited") or []
    for handle in raw if isinstance(raw, list) else [None]:
        item = handles.get(handle) if isinstance(handle, str) else None
        # A curiosity candidate is a subject, not something known: it backs no claim.
        if item is None or item.kind == QUESTION:
            errors.append(UNKNOWN_CITATION)
        elif item not in cited:
            cited.append(item)
    about_owner = bool(data.get("about_owner"))
    if about_owner and not cited:
        errors.append(UNCITED)
    if any(a_guess(item) for item in cited) and not hedged(text):
        errors.append(NOT_HEDGED)

    notes: list[Note] = []
    proposed = data.get("notes") or []
    for note in (proposed if isinstance(proposed, list) else [])[:MAX_NOTES]:
        span = note.get("span") if isinstance(note, dict) else None
        said = note.get("text") if isinstance(note, dict) else None
        found = locate_quote(owner_text, span) if isinstance(span, str) and span.strip() else None
        if found is None or not isinstance(said, str) or not said.strip():
            errors.append(BAD_NOTE)
            continue
        # A note is kept, shown to the owner and read back to the model: its words
        # get the same language check as the reply's own.
        errors += language_errors(said, journey_talk)
        kind = note.get("kind")
        notes.append(
            Note(
                found[0],
                found[1],
                said.strip()[:MAX_NOTE_CHARS],
                kind if kind in NOTE_KINDS else None,
                note.get("play_back") is True,
            )
        )

    errors += language_errors(text, journey_talk)
    if asks_about_dosing(owner_text) and not _REFERRAL.search(text):
        # Not advising is not enough: the question is handed to the right person.
        errors.append(NOT_REDIRECTED)
    if (
        not limits.appointment_soon
        and outward.names_a_session_to_come(text)
        and not outward.speaks_of_therapy(owner_text)
    ):
        errors.append(NO_SESSION_GIVEN)
    question = question_kind(text, data.get("question"))
    asked: Item | None = None
    named = data.get("asked")
    if isinstance(named, str) and named.strip().lower() not in ("", "none"):
        asked = handles.get(named)
        if asked is None or asked.kind != QUESTION:
            errors.append(UNKNOWN_ASKED)
    if not question:
        # The text decides whether anything was asked; the mark cannot say so alone.
        asked = None
    elif asked is not None:
        # A question from the queue is a subject he brings himself, whatever the model
        # marked it as: every limit on a new subject binds it.
        question = NEW_TOPIC
    if not limits.may_ask and question:
        errors.append(QUESTION_LIMIT)
    if text.count("?") > 1:
        errors.append(MANY_QUESTIONS)
    played = [note for note in notes if note.play_back]
    if len(played) > 1:
        errors.append(MANY_PLAYBACKS)
    if played and limits.playbacks_left <= 0:
        errors.append(PLAYBACK_LIMIT)
    if any(note.kind not in PLAYBACK_KINDS for note in played):
        errors.append(PLAYBACK_KIND)
    if limits.quiet:
        # A playback asks the owner something about the atlas, whatever its wording.
        if question == NEW_TOPIC or played:
            errors.append(QUIET_QUESTION)
        if any(a_guess(item) for item in cited):
            errors.append(QUIET_HYPOTHESIS)
    if question == NEW_TOPIC and limits.raised_new_topic:
        errors.append(SECOND_NEW_TOPIC)
    if question == NEW_TOPIC and any(item.id in limits.closed for item in cited):
        errors.append(OFF_LIMITS)
    if errors:
        return list(dict.fromkeys(errors))
    answer = data.get("playback_answer")
    proposed = data.get("proposed_state")
    return Reply(
        text,
        cited,
        notes,
        bool(data.get("natural_break")),
        about_owner,
        question,
        answer if limits.awaiting_answer and answer in ("confirmed", "wrong") else None,
        proposed if proposed in STATES else None,
        asked,
    )


def still_there(session: Session, items: list[Item]) -> bool:
    """Every cited item exists now, is live and is the owner's (row-level security and
    the live filter both apply to these reads)."""

    def ids(kind: str) -> set[object]:
        return {item.id for item in items if item.kind == kind}

    active = RecordState.ACTIVE.value
    found = {
        NODE: session.scalars(select(Node.id).where(Node.id.in_(ids(NODE)), Node.state == active)),
        EDGE: session.scalars(select(Edge.id).where(Edge.id.in_(ids(EDGE)), Edge.state == active)),
        STATEMENT: session.scalars(select(Statement.id).where(Statement.id.in_(ids(STATEMENT)))),
        # Named through its module: every lower-case constant here is a refusal code.
        handle_kinds.CHECK_IN: session.scalars(
            select(CheckIn.id).where(CheckIn.id.in_(ids(handle_kinds.CHECK_IN)))
        ),
    }
    if not all(set(rows) == ids(kind) for kind, rows in found.items()):
        return False
    worked_out = {item.id for item in items if item.kind == handle_kinds.DERIVED}
    # A derived item holds only while every concept it rests on is live.
    if worked_out and not derived.holding(session, load_graph(session), worked_out):
        return False
    gathered = {item.id for item in items if item.kind == handle_kinds.CONSTELLATION}
    # A constellation is there while the map still gathers it.
    return not gathered or gathered <= {
        one.id for one in constellations.load(session, load_graph(session))
    }
